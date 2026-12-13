import * as T from "three";
import { ASSETS } from "./shared";

function image(name:string,srgb=true){
  const t=new T.TextureLoader().load(ASSETS+"syringa_"+name+".jpg");
  if(srgb)t.colorSpace=T.SRGBColorSpace;
  t.anisotropy=4;
  return t;
}

// Poly Haven Tree Small 02, adapted in tools/tramontana/build_tree.py.
// Preserve the original forks and the local axes of the small folded sprigs.
export function streetTrees(parent:T.Group,asset:T.Object3D,time:T.IUniform<number>){
  const bark=new T.MeshStandardMaterial({
    map:image("bark"),normalMap:image("bark_nor",false),vertexColors:true,
    roughness:.93,normalScale:new T.Vector2(.68,.68)
  });
  const leaves=new T.MeshLambertMaterial({
    map:image("leaves"),alphaMap:image("leaves_alpha",false),vertexColors:true,
    alphaTest:.39,side:T.DoubleSide
  });
  leaves.onBeforeCompile=s=>{
    s.uniforms.breeze=time;
    s.vertexShader="uniform float breeze;\n"+s.vertexShader.replace("#include <begin_vertex>",`
      #include <begin_vertex>
      float phase=dot(instanceMatrix[3].xz,vec2(.19,.29))+position.x*2.1+position.z;
      float wind=sin(phase+breeze*1.64)*.014+sin(phase*3.7+breeze*3.6)*.0055;
      transformed.xz+=vec2(wind,wind*.54)*smoothstep(.28,.95,uv.y);
    `);
    s.fragmentShader=s.fragmentShader.replace("#include <normal_fragment_begin>",`
      #include <normal_fragment_begin>
      // Normals point out of the whole crown, including on the leaf backs.
      normal*=faceDirection;
    `).replace("#include <opaque_fragment>",`
      outgoingLight+=diffuseColor.rgb*vec3(.28,.31,.29);
      #include <opaque_fragment>
    `);
  };
  const trees:{matrix:T.Matrix4,tint:T.Color,level:number}[]=[];
  const place=(x:number,z:number,h:number,width:number,yaw:number)=>{
    const o=new T.Object3D();
    o.position.set(x,-.087,z);
    o.rotation.y=yaw;
    // Keep the lowest folded tips above a standing avatar, even on the
    // shortest of the original five-metre plots.
    const scale=Math.max(h,6.48)/4.54;
    o.scale.set(width/3.62,scale,width/4.1);
    o.updateMatrix();
    const tint=new T.Color(1.16+.22*Math.cos(yaw),1.19,1.34+.28*Math.sin(yaw));
    trees.push({matrix:o.matrix,tint,level:-1});
  };
  const finish=()=>{
    const mesh=(name:string,mat:T.Material)=>{
      const source=asset.getObjectByName(name) as T.Mesh;
      const m=new T.InstancedMesh(source.geometry.clone(),mat,trees.length);
      m.name="Piazza · "+name;
      m.receiveShadow=m.castShadow=true;
      m.instanceMatrix.setUsage(T.DynamicDrawUsage);
      parent.add(m);
      return m;
    };
    const levels=[0,1].map(i=>({wood:mesh("Wood"+i,bark),crown:mesh("Crown"+i,leaves)}));
    // Repack only when a tree crosses a distance threshold. Hysteresis
    // prevents repeated switches as the follow camera idles near a boundary.
    return (x:number,z:number,detail:number)=>{
      let dirty=false;
      for(const t of trees){
        const e=t.matrix.elements;
        const d2=(x-e[12])**2+(z-e[14])**2;
        const level=d2<(19*detail+(t.level===0?3:0))**2?0:1;
        if(t.level!==level){t.level=level;dirty=true}
      }
      if(!dirty)return;
      for(const [i,{wood,crown}] of levels.entries()){
        let count=0;
        for(const t of trees){
          if(t.level!==i)continue;
          wood.setMatrixAt(count,t.matrix);
          crown.setMatrixAt(count,t.matrix);
          crown.setColorAt(count,t.tint);
          count++;
        }
        for(const group of [wood,crown]){
          group.visible=count>0;
          group.count=count;
          if(!count)continue;
          group.instanceMatrix.needsUpdate=true;
          if(group.instanceColor)group.instanceColor.needsUpdate=true;
          group.computeBoundingSphere();
          group.boundingSphere!.radius+=.17;
        }
      }
    };
  };
  return {place,finish};
}
