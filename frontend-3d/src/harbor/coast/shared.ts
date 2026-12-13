import * as T from "three";

export const SUN = new T.Vector3(1.01, .88, .65).normalize();
export const SEA_LEVEL = -.32;
export const ASSETS = "/3d/assets/harbor/";
export function random(seed: number) {
  return () => (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296;
}

export function canvas(w: number, h = w) {
  const el = document.createElement("canvas");
  el.width = w;
  el.height = h;
  return el.getContext("2d")!;
}

export function painted(ctx: CanvasRenderingContext2D, color = true) {
  const t = new T.CanvasTexture(ctx.canvas);
  if (color) t.colorSpace = T.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}

export function surface(name: string, normal = false) {
  const tex = new T.TextureLoader().load(ASSETS + name + (normal ? "_nor_gl" : "_diff") + "_1k.jpg");
  tex.wrapS = tex.wrapT = T.RepeatWrapping;
  if (!normal) tex.colorSpace = T.SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

// One geometry / material per family. Transform and colour arrays are uploaded once.
export class Batch {
  private transforms: number[] = [];
  private colors: number[] = [];
  private dummy = new T.Object3D();
  private tint = new T.Color();
  constructor(private geometry: T.BufferGeometry, private material: T.Material) {}
  add(x:number,y:number,z:number,w:number,h:number,d:number,color:T.ColorRepresentation,
      yaw=0,pitch=0,roll=0) {
    const p = this.dummy;
    p.position.set(x,y,z);
    p.scale.set(w,h,d);
    p.rotation.set(pitch,yaw,roll,"YXZ");
    p.updateMatrix();
    this.matrix(p.matrix,color);
  }
  matrix(m:T.Matrix4,color:T.ColorRepresentation) {
    m.toArray(this.transforms,this.transforms.length);
    this.tint.set(color).toArray(this.colors,this.colors.length);
  }
  finish(parent:T.Object3D,name:string,cast=true,receive=true) {
    const mesh=new T.InstancedMesh(this.geometry,this.material,this.transforms.length/16);
    mesh.instanceMatrix.array.set(this.transforms);
    mesh.instanceColor = new T.InstancedBufferAttribute(new Float32Array(this.colors),3);
    mesh.name=name;
    mesh.castShadow=cast;
    mesh.receiveShadow=receive;
    parent.add(mesh);
    return mesh;
  }
}

// Only dispose resources owned by this town, never the cached character GLBs.
export function disposeTown(town:T.Object3D) {
  const owned = new Set<{dispose():void}>();
  town.traverse(node=>{
    if(node instanceof T.DirectionalLight) owned.add(node.shadow);
    if(!(node instanceof T.Mesh))return;
    if(node instanceof T.InstancedMesh)owned.add(node);
    owned.add(node.geometry);
    for (const mat of [node.material].flat()) {
      owned.add(mat);
      for(const field of Object.values(mat)) if(field instanceof T.Texture) owned.add(field);
    }
  });
  owned.forEach(item=>item.dispose());
}
