import * as THREE from 'three';

// Dimensions are in metres. Only the exterior shells use bespoke geometry.
// All repetitive details share one instanced draw per material across the town.
const STUCCO = [0xffcd78, 0xf29b7d, 0xffe8b7, 0xffbb85, 0xf0ac94, 0xffdb92];
const CLAY = [0xc65339, 0xde7045, 0xd8603b, 0xb75039, 0xe97e51, 0xcf583b];
const SHUTTERS = [0x185a49, 0x276757, 0x164d40, 0x1c6454, 0x346854];
const LINEN = 0xfff1d2, STONE = 0xd6b894, IRON = 0x263c3a;
const clamp = THREE.MathUtils.clamp;

function hash(id) {
  let n = 17;
  for (const ch of String(id)) n = (Math.imul(n, 31) + ch.charCodeAt(0)) >>> 0;
  return n;
}

// Tiny, repeatable, mipmapped textures keep small tiles and louvres from
// turning into thousands of extra shadow-casting meshes. No external assets.
function pattern(width, height, pixel, repeat = false) {
  const bytes = new Uint8Array(width * height * 4);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const rgb = pixel(x, y);
      bytes.set([rgb >> 16, (rgb >> 8) & 255, rgb & 255, 255], 4 * (x + width * y));
    }
  }
  const map = new THREE.DataTexture(bytes, width, height);
  map.colorSpace = THREE.SRGBColorSpace;
  if (repeat) map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.generateMipmaps = true;
  map.minFilter = THREE.LinearMipmapLinearFilter;
  map.magFilter = THREE.LinearFilter;
  map.anisotropy = 4;
  map.needsUpdate = true;
  return map;
}

function makeBatches() {
  const tiles = pattern(64, 64, (x, y) => {
    const ridge = Math.sin((x % 16) * Math.PI / 16);
    const light = 192 + 51 * ridge + ((x >> 4) * 7 + (y >> 4) * 11) % 13;
    const v = Math.floor(light * (y % 16 === 0 ? .70 : y % 16 === 1 ? 1.04 : .98));
    return Math.min(255, v) * 0x010101;
  }, true);
  const louvres = pattern(32, 64, (x, y) =>
    x < 3 || x > 28 || y < 3 || y > 60 || Math.abs(y - 32) < 2 ? 0xffffff :
      [0x8f9190, 0xbebebd, 0xe5e5e4, 0xf4f4f3][y % 4]);
  const windowMap = pattern(64, 96, (x, y) => {
    if (x < 5 || x > 58 || y < 4 || y > 91) return 0xffefd2;
    if (x < 8 || x > 55 || y < 7 || y > 88) return 0x394f4d;
    if (Math.abs(x - 32) < 2 || Math.abs(y - 62) < 2) return 0xfff3da;
    if (y - x > 12 && y - x < 23) return 0x89bbbf;
    return y > 62 ? 0x497780 : y > 24 ? 0x5b909e : 0x396473;
  });
  const canopy = tint => pattern(64, 8, x => (x >> 3) % 2 ? 0xfff4d9 : tint);
  const cube = new THREE.BoxGeometry();
  const batch = (material, geometry = cube) => ({ material, geometry, matrices: [], colors: [] });
  const parts = {
    trim: batch(new THREE.MeshStandardMaterial({ roughness: .84 })),
    shutter: batch(new THREE.MeshStandardMaterial({ map: louvres, roughness: .76 }), new THREE.PlaneGeometry()),
    pane: batch(new THREE.MeshStandardMaterial({ map: windowMap, roughness: .28 }), new THREE.PlaneGeometry()),
    awning: batch(new THREE.MeshStandardMaterial({ map: canopy(0x13735b), roughness: .9 })),
    crimson: batch(new THREE.MeshStandardMaterial({ map: canopy(0xd7533b), roughness: .9 })),
  };
  const wall = { positions: [], colors: [] };
  const roof = { positions: [], colors: [], uvs: [] };
  const matrix = new THREE.Matrix4(), pos = new THREE.Vector3(), scale = new THREE.Vector3();
  const q = new THREE.Quaternion(), euler = new THREE.Euler(), color = new THREE.Color();

  function part(kind, x, y, z, w, h, d, tint, yaw = 0, pitch = 0, roll = 0) {
    const pool = parts[kind];
    q.setFromEuler(euler.set(pitch, yaw, roll, 'YXZ'));
    matrix.compose(pos.set(x, y, z), q, scale.set(w, h, d));
    matrix.toArray(pool.matrices, pool.matrices.length);
    color.set(tint).toArray(pool.colors, pool.colors.length);
  }
  function vertex(pool, x, y, z, tint) {
    pool.positions.push(x, y, z);
    color.set(tint).toArray(pool.colors, pool.colors.length);
  }
  function finish() {
    const group = new THREE.Group();
    group.name = 'Portofino · architecture';
    function attach(mesh, name) {
      mesh.name = name;
      mesh.castShadow = mesh.receiveShadow = true;
      group.add(mesh);
    }
    for (const [name, pool] of Object.entries({ wall, roof })) {
      if (!pool.positions.length) continue;
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute('position', new THREE.Float32BufferAttribute(pool.positions, 3));
      geometry.setAttribute('color', new THREE.Float32BufferAttribute(pool.colors, 3));
      if (pool.uvs) geometry.setAttribute('uv', new THREE.Float32BufferAttribute(pool.uvs, 2));
      geometry.computeVertexNormals();
      attach(new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({
        vertexColors: true, roughness: .91, map: pool.uvs ? tiles : null,
      })), name);
    }
    for (const [name, pool] of Object.entries(parts)) {
      if (!pool.matrices.length) continue;
      const mesh = new THREE.InstancedMesh(pool.geometry, pool.material, pool.matrices.length / 16);
      mesh.instanceMatrix.array.set(pool.matrices);
      mesh.instanceColor = new THREE.InstancedBufferAttribute(new Float32Array(pool.colors), 3);
      attach(mesh, name);
    }
    return group;
  }
  return { wall, roof, vertex, part, finish };
}

function footprintOf(building) {
  const points = [];
  for (const [x, z] of building.footprint) {
    const p = new THREE.Vector2(x, z);
    if (!points.length || points.at(-1).distanceToSquared(p) > .0001) points.push(p);
  }
  if (points.length > 1 && points[0].distanceToSquared(points.at(-1)) < .0001) points.pop();
  if (points.length < 3 || Math.abs(THREE.ShapeUtils.area(points)) < .1) return null;
  // Positive winding in the horizontal x,z plane. Outward normal is (dz,-dx).
  if (THREE.ShapeUtils.isClockWise(points)) points.reverse();
  const edges = points.map((a, i) => {
    const b = points[(i + 1) % points.length];
    const length = a.distanceTo(b);
    const nx = (b.y - a.y) / length, nz = (a.x - b.x) / length;
    return { a, b, nx, nz, length, x: (a.x + b.x) / 2, z: (a.y + b.y) / 2, yaw: Math.atan2(nx, nz) };
  });
  const base = building.baseY ?? 0;
  return { ...building, points, edges, base, top: base + building.h, seed: hash(building.id) };
}

function walls(batch, b, tint) {
  const shape = new THREE.Shape(b.points.map(p => new THREE.Vector2(p.x, -p.y)));
  const hull = new THREE.ExtrudeGeometry(shape, { depth: b.h, bevelEnabled: false });
  const vertices = hull.getAttribute('position');
  for (let i = 0; i < vertices.count; i++) {
    batch.vertex(batch.wall, vertices.getX(i), b.base + vertices.getZ(i), -vertices.getY(i), tint);
  }
  hull.dispose();
}

// Split every triangulated roof face at its ridge. Each half is exactly planar,
// including concave plots where the ridge can be several disjoint segments.
function pitchedRoof(batch, b, stucco, clay) {
  const edge = b.edges.reduce((a, e) => a.length > e.length ? a : e);
  const along = p => -edge.nz * p.x + edge.nx * p.y;
  const across = p => edge.nx * p.x + edge.nz * p.y;
  const values = b.points.map(across);
  const low = Math.min(...values), high = Math.max(...values);
  const mid = (low + high) / 2, span = (high - low) / 2;
  const rise = Math.min(1.95, span * .38);
  const slope = rise / span;
  const height = p => b.top + .15 + rise - Math.abs(across(p) - mid) * slope;
  const intersect = (a, c) => a.clone().lerp(c, (mid - across(a)) / (across(c) - across(a)));
  function roofVertex(p) {
    batch.vertex(batch.roof, p.x, height(p), p.y, clay);
    batch.roof.uvs.push(along(p) / .90, Math.abs(across(p) - mid) / 1.12);
  }
  for (const indices of THREE.ShapeUtils.triangulateShape(b.points, [])) {
    const triangle = indices.map(i => b.points[i]);
    for (const sign of [-1, 1]) {
      const half = [];
      triangle.forEach((a, i) => {
        const c = triangle[(i + 1) % 3];
        const da = sign * (across(a) - mid), dc = sign * (across(c) - mid);
        if (da >= 0) half.push(a);
        if (da * dc < 0) half.push(intersect(a, c));
      });
      if (half.length < 3) continue;
      if (!THREE.ShapeUtils.isClockWise(half)) half.reverse();
      for (let k = 2; k < half.length; k++) {
        roofVertex(half[0]); roofVertex(half[k - 1]); roofVertex(half[k]);
      }
    }
  }

  const crossings = [];
  function beam(a, c, width, depth, lift, tint) {
    const delta = height(c) - height(a);
    const length = a.distanceTo(c);
    if (length < .001) return;
    batch.part('trim', (a.x + c.x) / 2, (height(a) + height(c)) / 2 + lift, (a.y + c.y) / 2,
      Math.hypot(length, delta) + .04, width, depth, tint,
      Math.atan2(a.y - c.y, c.x - a.x), 0, Math.atan2(delta, length));
  }
  function gable(a, c) {
    const v = (p, y) => batch.vertex(batch.wall, p.x, y, p.y, stucco);
    v(a, b.top); v(a, height(a)); v(c, height(c));
    v(a, b.top); v(c, height(c)); v(c, b.top);
    beam(a, c, .15, .34, -.047, clay);
  }
  for (const { a, b: c } of b.edges) {
    if ((across(a) < mid) !== (across(c) < mid)) {
      const r = intersect(a, c);
      crossings.push(r);
      gable(a, r); gable(r, c);
    } else gable(a, c);
  }
  crossings.sort((a, c) => along(a) - along(c));
  for (let i = 1; i < crossings.length; i += 2) beam(crossings[i - 1], crossings[i], .16, .24, .04, clay);
  if (b.seed % 3 !== 0 && edge.length > 4 && span > 1.5) {
    const p = edge.a.clone().lerp(edge.b, .33);
    p.x -= edge.nx * .95; p.y -= edge.nz * .95;
    if (contains(b, p.x, p.y)) {
      const y = height(p);
      batch.part('trim', p.x, y + .33, p.y, .54, 1.18, .50, stucco, edge.yaw);
      batch.part('trim', p.x, y + .94, p.y, .68, .16, .64, clay, edge.yaw);
      batch.part('trim', p.x, y + 1.08, p.y, .36, .16, .32, IRON, edge.yaw);
    }
  }
}

function contains(b, x, z) {
  let inside = false;
  for (const { a, b: c } of b.edges) {
    if ((a.y > z) !== (c.y > z) && x < a.x + (z - a.y) * (c.x - a.x) / (c.y - a.y)) inside = !inside;
  }
  return inside;
}

// Test only the lots in the current bucket. Party walls are common in OSM
// harbour blocks, so only expose details above the adjoining roofline.
function neighbourHeights(buildings) {
  const buckets = new Map(), tile = n => Math.floor(n / 12);
  for (const b of buildings) {
    const xs = b.points.map(p => tile(p.x)), zs = b.points.map(p => tile(p.y));
    for (let x = Math.min(...xs); x <= Math.max(...xs); x++) {
      for (let z = Math.min(...zs); z <= Math.max(...zs); z++) {
        const key = x + ':' + z;
        if (!buckets.has(key)) buckets.set(key, []);
        buckets.get(key).push(b);
      }
    }
  }
  return (x, z) => {
    let y = -Infinity;
    for (const b of buckets.get(tile(x) + ':' + tile(z)) ?? []) {
      if (contains(b, x, z)) y = Math.max(y, b.top + .6);
    }
    return y;
  };
}

function decorate(batch, b, blockedTo) {
  const floors = clamp(Math.round(b.h / 3), 1, 7);
  const level = b.h / floors;
  const green = SHUTTERS[b.seed % SHUTTERS.length];
  const commerce = ['agency', 'hotel', 'shop', 'cafe', 'library', 'workshop'].includes(b.id);
  const striped = b.seed % 2 === 0 || b.id === 'cafe' ? 'crimson' : 'awning';
  let entrance, best = 0;
  const facades = [];
  for (const edge of b.edges) {
    const { x, z, nx, nz, length, yaw } = edge;
    if (length < .7) continue;
    const make = (kind, u, y, v, w, h, d, tint, pitch = 0) =>
      batch.part(kind, x + u * nz + v * nx, b.base + y, z - u * nx + v * nz,
        w, h, d, tint, yaw, pitch);
    const box = (...args) => make('trim', ...args);
    const bays = [];
    const n = length < 1.66 ? 0 : Math.max(1, Math.floor(length / 2.32));
    for (let i = 0; i < n; i++) {
      const width = length / n, u = -length / 2 + (i + .5) * width;
      const px = x + u * nz, pz = z - u * nx;
      const hidden = blockedTo(px + nx * .32, pz + nz * .32) - b.base;
      if (hidden >= b.h) continue;
      const open = blockedTo(px + nx * 1.12, pz + nz * 1.12) <= b.base;
      const bay = { u, width, i, hidden, open };
      bays.push(bay);
      const score = Math.min(length, 12) * (1.1 + .65 * nz) - .43 * Math.abs(u);
      if (hidden <= 0 && open && score > best) {
        entrance = bay;
        best = score;
      }
    }
    if (bays.length) facades.push({ bays, box, make, length });
  }

  for (const { bays, box, make, length } of facades) {
    const front = bays.includes(entrance);
    box(0, .26, .016, length, .52, .10, STONE);
    box(0, b.h - .14, .045, length, .2, .20, LINEN);
    box(0, b.h - .32, .02, length, .08, .115, STONE);
    if (floors > 1) box(0, level, .02, length, .15, .14, LINEN);
    for (const bay of bays) {
      const { u, width, i, hidden, open } = bay;
      for (let floor = 0; floor < floors; floor++) {
        const floorY = floor * level;
        if (floorY + .28 <= hidden) continue;
        const door = bay === entrance && !floor;
        const retail = !floor && open && front && (commerce || b.seed % 3 === 0);
        const h = Math.min(level * .57, 1.88);
        const w = Math.min(width * .45, 1.23);
        if (door || retail) {
          const dw = Math.min(door ? 1.52 : 1.94, width * .78);
          const dh = Math.min(level * .79, 2.50);
          box(u, dh / 2, .042, dw + .22, dh + .12, .14, LINEN);
          box(u, dh / 2, .116, dw, dh, .055, green);
          make('pane', u, dh * .61, .16, dw - .18, dh * .66, 1, 0xd8eeee);
          if (door) {
            box(u, dh * .45, .17, .065, dh * .9, .055, green);
            box(u - .13, dh * .43, .21, .052, .33, .058, 0xffc653);
            box(u, .075, .21, dw + .35, .15, .49, LINEN);
          }
          if (retail) {
            const aw = Math.min(width * .96, 2.42);
            make(striped, u, dh + .04, .56, aw, .10, 1.22, 0xffffff, .31);
            make(striped, u, dh - .23, 1.12, aw, .21, .08, 0xffffff);
          } else box(u, dh + .09, .11, dw + .46, .19, .33, LINEN);
          continue;
        }
        const bottom = floorY + (level - h) * .52;
        const y = bottom + h / 2;
        make('pane', u, y, .056, w, h, 1, (b.seed + i + floor) % 5 ? 0xffffff : 0xefd0a1);
        const shutterWidth = Math.min(w * .45, (width - w) * .41);
        for (const dir of [-1, 1]) {
          make('shutter', u + dir * (w / 2 + shutterWidth * .5 + .03), y, .10,
            shutterWidth, h, 1, green);
        }
        box(u, bottom - .055, .09, w + .24, .115, .26, LINEN);
        const balcony = front && open && floor === 1 && (bay === entrance || b.id === 'hotel');
        if (balcony) {
          const bw = Math.min(width * .88, 2.15);
          box(u, floorY + .1, .38, bw, .18, .84, LINEN);
          box(u, floorY + .97, .76, bw, .06, .07, IRON);
          for (let j = 0; j <= 6; j++) box(u + (j / 6 - .5) * bw, floorY + .56, .76, .037, .83, .037, IRON);
          for (const dir of [-1, 1]) box(u + dir * bw / 2, floorY + .97, .38, .055, .06, .76, IRON);
        } else if (open && (floor + 3 * i + b.seed) % 7 === 0) {
          box(u, bottom + .025, .22, w * .9, .19, .23, 0xb85534);
          box(u, bottom + .17, .22, w * .96, .15, .26, 0x59933f);
          box(u - .16, bottom + .26, .24, w * .42, .12, .20, 0xe9414b);
        }
      }
    }
  }
}

/** Render world-space OpenStreetMap footprints. */
export function addArchitecture(scene, buildings) {
  const lots = buildings.map(footprintOf).filter(Boolean);
  const blockedTo = neighbourHeights(lots);
  const batch = makeBatches();
  for (const b of lots) {
    const stucco = b.color ?? STUCCO[b.seed % STUCCO.length];
    walls(batch, b, stucco);
    pitchedRoof(batch, b, stucco, CLAY[b.seed % CLAY.length]);
    decorate(batch, b, blockedTo);
  }
  const group = batch.finish();
  scene.add(group);
  return group;
}
