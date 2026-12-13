import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

// Cut only the original extruded storeys. Keep caps, party walls, the separate
// gable triangles and the source map untouched. Coordinates are in wall space.
export function openWindows(wall:T.BufferGeometry, panes:T.InstancedMesh,hidden:ReadonlySet<number>=new Set<number>()){
  const vertex=wall.getAttribute("position"), norm=wall.getAttribute("normal");
  const tint=wall.getAttribute("color"), pos:number[]=[], colours:number[]=[],eaves:number[]=[];
  const marks=new Set<number>(),m=new T.Matrix4();
  const candidates=[];
  for(let i=0;i<panes.count;i++){
    if(hidden.has(i))continue;
    panes.getMatrixAt(i,m);
    const e=m.elements,w=Math.hypot(e[0],e[2]);
    if(e[13]<1.84&&w>1.27)continue;
    candidates.push({i,x:e[12],y:e[13],z:e[14],nx:e[8],nz:e[10],w,h:e[5]});
  }
  for(let i=0;i<vertex.count;){
    const nx=norm.getX(i),nz=norm.getZ(i);
    function copy(height?:number){
      for(let j=i;j<i+3;j++){
        pos.push(vertex.getX(j),vertex.getY(j),vertex.getZ(j));
        eaves.push(height===undefined ? 2 : height-vertex.getY(j));
        colours.push(tint.getX(j),tint.getY(j),tint.getZ(j));
      }
      i+=3;
    }
    if(Math.abs(norm.getY(i))>.01||i+5>=vertex.count||vertex.getY(i)>.02||
       Math.abs(norm.getX(i+3)-nx)>.001||Math.abs(norm.getZ(i+3)-nz)>.001){
      copy();continue;
    }
    const plane=nx*vertex.getX(i)+nz*vertex.getZ(i);
    let lo=Infinity,hi=-Infinity,top=0;
    for(let j=i;j<i+6;j++){
      const u=vertex.getX(j)*nz-vertex.getZ(j)*nx;
      lo=Math.min(lo,u);hi=Math.max(hi,u);
      top=Math.max(top,vertex.getY(j));
    }
    if(hi-lo<1||top<2.1){copy();continue}
    const exterior=[[lo,0],[hi,0],[hi,top],[lo,top]].map(([x,y])=>new T.Vector2(x,y));
    const openings:T.Vector2[][]=[];
    const corners=(l:number,b:number,r:number,t:number)=>
      [new T.Vector2(l,b),new T.Vector2(l,t),new T.Vector2(r,t),new T.Vector2(r,b)];
    for(const p of candidates){
      if(marks.has(p.i)||Math.abs(p.nx-nx)>.001||Math.abs(p.nz-nz)>.001)continue;
      if(Math.abs(nx*p.x+nz*p.z-plane-.056)>.003)continue;
      const u=nz*p.x-nx*p.z,w=p.w*.49,h=p.h*.49;
      if(u-w<=lo||u+w>=hi||p.y-h<=0||p.y+h>=top)continue;
      if(openings.some(o=>u+w>=o[0].x&&u-w<=o[2].x&&p.y+h>=o[0].y&&p.y-h<=o[2].y))continue;
      marks.add(p.i);
      openings.push(corners(u-w,p.y-h,u+w,p.y+h));
    }
    if(!openings.length){copy(top);copy(top);continue}
    const points=exterior.concat(...openings);
    const colour=[tint.getX(i),tint.getY(i),tint.getZ(i)];
    function emit(p:T.Vector2,d=0,k=1){
      pos.push(nz*p.x+nx*(plane-d),p.y,-nx*p.x+nz*(plane-d));
      eaves.push(top-p.y);
      colours.push(colour[0]*k,colour[1]*k,colour[2]*k);
    }
    for(const tri of T.ShapeUtils.triangulateShape(exterior,openings))
      for(const j of tri)emit(points[j]);
    for(const opening of openings)for(let k=0;k<4;k++){
      const a=opening[k],b=opening[(k+1)%4];
      emit(a);emit(a,.258,.42);emit(b);
      emit(a,.258,.42);emit(b,.258,.42);emit(b);
    }
    i+=6;
  }
  wall.setAttribute("position",new T.Float32BufferAttribute(pos,3));
  wall.setAttribute("color",new T.Float32BufferAttribute(colours,3));
  wall.setAttribute("eaves",new T.Float32BufferAttribute(eaves,1));
  wall.deleteAttribute("normal");
  wall.computeVertexNormals();
  return marks;
}

// Louvres and hinge pins are merged into a reusable relief. Distant windows
// keep the old painted wood behind this close-range detail.
export function shutterLeaf(){
  const pieces:T.BufferGeometry[]=[];
  for(const x of [-.464,.464])pieces.push(new T.BoxGeometry(.072,1,.027).translate(x,0,.009));
  for(const y of [-.479,0,.479])pieces.push(new T.BoxGeometry(.89,.039,.026).translate(0,y,.012));
  for(const sign of [-1,1])for(let i=0;i<13;i++){
    const y=sign*.24+(i-6)*.033;
    pieces.push(new T.BoxGeometry(.865,.031,.017).rotateX(-.76).translate(0,y,.018));
  }
  const geo=mergeGeometries(pieces);
  for(const part of pieces)part.dispose();
  return geo;
}

export function gatheredLinen(){
  const g=new T.PlaneGeometry(1,1,28,5);
  const p=g.getAttribute("position");
  for(let i=0;i<p.count;i++){
    const u=p.getX(i)+.5,t=.5-p.getY(i),fold=Math.cos(34*u+.63*Math.sin(t*3.8+u*2.2));
    p.setXYZ(i,(u-.5)*(.88+.1*t)-.25*Math.sin(t*2.66),p.getY(i)+.009*fold*t,.017*fold);
  }
  g.computeVertexNormals();
  return g;
}
