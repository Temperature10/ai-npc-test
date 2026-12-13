import * as T from "three";

// Authoring-space seats in the GLBs are at different heights and some are
// half a metre behind the origin. Calibrate once, while the rig is unparented.
export function seatedClips(rig:T.Object3D, own:T.AnimationClip[], donor:T.AnimationClip[],
                            scale:number, ground:number, height:number) {
  const hips = rig.getObjectByName("mixamorigHips");
  if (!hips?.parent) return [];
  const native = own.find(a=>a.name==="Sitting_Answering_Questions"||a.name==="Sit_Cross_Legged");
  const source = native ?? donor.find(a=>a.name==="Sitting_Answering_Questions");
  if (!source) return [];
  const root = source.tracks.find(t=>t.name===hips.name+".position");
  if (!root) return [];
  const parent = hips.parent;
  // Missing clips use the player's joint rotations, never the player's bone lengths.
  const joints = source.tracks.filter(t=>t!==root && (native ||
    (t.name.endsWith(".quaternion") && rig.getObjectByName(t.name.split(".")[0]))));
  return [0.509,0.545].map((surface,index)=>{
    const local = parent.worldToLocal(new T.Vector3(0,(surface+.09*height-ground)/scale,(index ? .015 : .05)/scale));
    const track = root.clone();
    for(let i=0;i<track.values.length;i+=3) {
      track.values[i]=local.x;
      track.values[i+1]=local.y;
      track.values[i+2]=local.z;
      if(native) {
        for(let j=0;j<3;j++) track.values[i+j]+=root.values[i+j]-root.values[j];
      }
    }
    return new T.AnimationClip(index?"harbor_chair":"harbor_bench",source.duration,[...joints,track]);
  });
}

// The original garment is skinned to the upper legs and can dip through the
// slats. Work in metres after skinning, using only the harbor rig's private
// materials. Fold fabric over the front edge without flattening the shins.
export function seatContact(rig:T.Object3D, scale:number, ground:number) {
  const support=new T.Vector3(); // top, front, animation blend
  const copies:T.Material[]=[];
  const unit=new T.Matrix4().makeScale(scale,scale,scale).setPosition(0,ground,0);
  rig.traverse(mesh=>{
    if(!(mesh instanceof T.SkinnedMesh))return;
    const toSeat=unit.clone().multiply(mesh.matrixWorld);
    const fromSeat=toSeat.clone().invert();
    const fit=(base:T.Material)=>{
      const mat=base.clone();
      copies.push(mat);
      mat.onBeforeCompile=shader=>{
        shader.uniforms.uSeat={value:support};
        shader.uniforms.toSeat={value:toSeat};
        shader.uniforms.fromSeat={value:fromSeat};
        shader.vertexShader="uniform vec3 uSeat; uniform mat4 toSeat, fromSeat;\n"+
          shader.vertexShader.replace("#include <skinning_vertex>",`
            #include <skinning_vertex>
            if (uSeat.z > 0.) {
              vec3 body=(toSeat*vec4(transformed,1.)).xyz;
              vec2 overlap=uSeat.xy + .004 - body.yz;
              if (min(overlap.x,overlap.y)>0.) {
                float fold=smoothstep(-.075,.075,overlap.x-overlap.y);
                body.yz+=overlap*min(vec2(1.),2.*vec2(1.-fold,fold));
              }
              body.y=max(.005,body.y);
              transformed=mix(transformed,(fromSeat*vec4(body,1.)).xyz,uSeat.z);
            }`);
      };
      return mat;
    };
    mesh.material=Array.isArray(mesh.material)?mesh.material.map(fit):fit(mesh.material);
  });
  return {
    update(bench?:T.AnimationAction,chair?:T.AnimationAction){
      const b=bench?.isRunning()?bench.getEffectiveWeight():0;
      const c=chair?.isRunning()?chair.getEffectiveWeight():0;
      support.set(c>b ? .545 : .509, c>b ? .26 : .286,Math.max(b,c));
    },
    dispose(){copies.forEach(mat=>mat.dispose())}
  };
}
