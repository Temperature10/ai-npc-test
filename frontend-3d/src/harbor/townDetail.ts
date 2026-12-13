import { Color, Group, InstancedMesh, Matrix4, type Object3D } from "three";

// The main camera sees this layer. The lower-resolution sea mirror skips it.
export const DETAIL_LAYER=1;

// Only static town decoration belongs here. Keep walls, roofs, glazing and boat
// hulls at every distance. A cell can lose its mouldings without losing a house.
function batchRule(name:string) {
  if(name.startsWith("Climbers"))return {size:41,range:47};
  if(name.startsWith("Botteghe"))return {size:27,range:39};
  if(name==="trim")return {size:56,range:95};
  if(name==="Gallery · wrought iron")return {size:36,range:34};
  if(name==="Copper drains")return {size:64,range:72};
  if(name==="Joinery · voussoirs" || name==="Joinery · fanlights")return {size:44,range:44};
  if(name==="Joinery · window sash")return {size:42,range:49};
  if(name==="Joinery · ambient shade" || name==="Joinery · hardware")return {size:44,range:40};
  if(name==="Joinery · louvres" || name==="Joinery · hinge pins")return {size:18,range:22};
  if(name==="Joinery · folded linen")return {size:27,range:35};
  if(name==="Joinery · terracotta")return {size:41,range:48};
  if(name.startsWith("Joinery"))return {size:48,range:60};
  if(name==="Wild grass" || name==="Roots · contact")return {size:56,range:44};
  if(name==="Sailing rails" || name==="Shopfront · bronze")return {size:56,range:66};
  if(name==="Geraniums" || name==="promenade · fruit")return {size:48,range:48};
  if(name.startsWith("Pines") || name.startsWith("Trunks"))return {size:80,range:0};
  if(name.startsWith("Maquis"))return {size:140,range:0};
  if(name==="promenade · block" || name==="promenade · post")return {size:64,range:0};
  return null;
}

interface DetailCell {mesh:InstancedMesh; x:number; z:number; radius:number; range:number}

// Draw one instance batch per visible neighbourhood, rather than submitting
// every window surround in the bay. The matrix and colour buffers stay static.
export function partitionTown(town:Object3D) {
  const sources:InstancedMesh[]=[];
  town.traverse(m=>{
    if(m instanceof InstancedMesh && m.count>=(m.name==="Gallery · wrought iron"?8:160) && !m.userData.partitioned && batchRule(m.name))
      sources.push(m);
  });
  const cells:DetailCell[]=[];
  const transform=new Matrix4(), tint=new Color();
  for(const source of sources) {
    const {size,range}=batchRule(source.name)!;
    const buckets=new Map<string,number[]>();
    for(let i=0;i<source.count;i++) {
      source.getMatrixAt(i,transform);
      const e=transform.elements;
      const key=Math.floor(e[12]/size)+","+Math.floor(e[14]/size);
      const bucket=buckets.get(key);
      if(bucket)bucket.push(i);
      else buckets.set(key,[i]);
    }
    const group=new Group();
    group.name=source.name;
    group.position.copy(source.position);
    group.quaternion.copy(source.quaternion);
    group.scale.copy(source.scale);
    source.parent!.add(group);
    source.removeFromParent();
    for(const indices of buckets.values()) {
      const tile=new InstancedMesh(source.geometry,source.material,indices.length);
      tile.name=source.name;
      tile.userData.partitioned=true;
      tile.castShadow=source.castShadow;
      tile.receiveShadow=source.receiveShadow;
      tile.renderOrder=source.renderOrder;
      tile.layers.mask=source.layers.mask;
      if(range)tile.layers.set(DETAIL_LAYER);
      for(let n=0;n<indices.length;n++) {
        source.getMatrixAt(indices[n],transform);
        tile.setMatrixAt(n,transform);
        if(source.instanceColor){
          source.getColorAt(indices[n],tint);
          tile.setColorAt(n,tint);
        }
      }
      // Three tests each bound independently for the main and water cameras.
      tile.computeBoundingSphere();
      group.add(tile);
      if(range) {
        tile.updateWorldMatrix(true,false);
        const sphere=tile.boundingSphere!.clone().applyMatrix4(tile.matrixWorld);
        cells.push({mesh:tile,x:sphere.center.x,z:sphere.center.z,radius:sphere.radius,range});
      }
    }
    // Frees the replaced instance buffers only. The tiles share geometry/material.
    source.dispose();
  }
  let prevX=Infinity,prevZ=Infinity,prevDetail=0;
  return (x:number,z:number,detail:number)=>{
    if(detail===prevDetail && (x-prevX)**2+(z-prevZ)**2<1)return;
    prevX=x;prevZ=z;prevDetail=detail;
    for(const cell of cells){
      const range=cell.radius+cell.range*detail+(cell.mesh.visible?4:0);
      cell.mesh.visible=(x-cell.x)**2+(z-cell.z)**2<=range*range;
    }
  };
}
