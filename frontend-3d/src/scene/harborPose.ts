import * as T from "three";

// Actors that share one gesture should not all shrug on the same frame.
// Deterministic offsets affect only the presentation, never the world clock.
const phases:Record<string,number>={hutao:.19,zhongli:.41,herta:.63,nicole:.82,aventurine:.52};
export function idleOffset(id:string,clip:T.AnimationClip) {
  if(clip.name!=="Stand_and_Chat" && clip.name!=="harbor_rest")return 0;
  return clip.duration*(phases[id]??0);
}

// This take turns its head 32–65 degrees left of the rig's forward axis.
// Reorient the entire take once, without overriding the authored head motion.
export function centeredStand(clip:T.AnimationClip):T.AnimationClip {
  if (clip.name !== "Stand_and_Chat") return clip;
  const turn = new T.Quaternion().setFromAxisAngle(new T.Vector3(0,1,0), Math.PI/4);
  return new T.AnimationClip(clip.name, clip.duration, clip.tracks.map(track=>{
    if (/Hips\.quaternion$/.test(track.name)){
      const next=track.clone(), q=new T.Quaternion();
      for(let i=0;i<next.values.length;i+=4){
        q.fromArray(track.values,i).premultiply(turn).normalize().toArray(next.values,i);
      }
      return next;
    }
    if (/Head\.quaternion$/.test(track.name)){
      // The nod is centred 15 degrees below eye level in this take.
      const lift=new T.Quaternion().setFromAxisAngle(new T.Vector3(1,0,0),-.235);
      const next=track.clone(), q=new T.Quaternion();
      for(let i=0;i<next.values.length;i+=4){
        q.fromArray(track.values,i).multiply(lift).normalize().toArray(next.values,i);
      }
      return next;
    }
    if (!/Hips\.position$/.test(track.name)) return track;
    const next=track.clone(), p=new T.Vector3(), center=new T.Vector3();
    for(let i=0;i<next.values.length;i+=3)center.add(p.fromArray(track.values,i));
    center.multiplyScalar(3/next.values.length);
    center.y=0;
    for(let i=0;i<next.values.length;i+=3){
      p.fromArray(track.values,i).sub(center).applyQuaternion(turn).toArray(next.values,i);
    }
    return next;
  }));
}

// Two rigs contain locomotion only. Keep their own bind rotations and proportions.
// A small shoulder drop, breathing and head motion replace the static A pose.
export function relaxedStand(rig:T.Object3D, mascot:boolean) {
  const times=[0,1.35,2.45,3.9,5.4];
  const tracks:T.QuaternionKeyframeTrack[]=[];
  function joint(name:string, axis:T.Vector3, angles:number[]){
    const bone=rig.getObjectByName("mixamorig"+name);
    if(!bone?.parent)return;
    axis.applyQuaternion(bone.parent.getWorldQuaternion(new T.Quaternion()).invert());
    const values=angles.flatMap(v=>new T.Quaternion().setFromAxisAngle(axis,v)
      .multiply(bone.quaternion).normalize().toArray());
    tracks.push(new T.QuaternionKeyframeTrack(bone.name+".quaternion",times,values));
  }
  const drop=mascot ? .185 : .535;
  for(const side of [-1,1]){
    joint(side>0?"LeftArm":"RightArm", new T.Vector3(-.14,0,-side).normalize(),
          [drop,drop-.035,drop+.012,drop-.024,drop]);
  }
  joint("Spine2",new T.Vector3(1,0,0),[0,-.028,.012,-.018,0]);
  joint("Head",new T.Vector3(.38,1,0).normalize(),[0,.086,.018,-.08,0]);
  if(mascot){
    // Raise the watch cap enough for the eyes to clear its visor.
    joint("Neck",new T.Vector3(1,0,0),[-.075,-.09,-.057,-.08,-.075]);
  }
  return new T.AnimationClip("harbor_rest",times[times.length-1],tracks);
}
