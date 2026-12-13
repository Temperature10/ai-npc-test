import * as T from "three";

// Solve two bones after the native sitting clip. Keep the rig's original lengths
// and twist; the pole keeps elbows down and knees clear of the footwell.
const a=new T.Vector3(),b=new T.Vector3(),c=new T.Vector3(),d=new T.Vector3();
const bend=new T.Vector3(),aim=new T.Vector3(),joint=new T.Vector3();
const rotation=new T.Quaternion(),frame=new T.Quaternion();
function align(bone:T.Object3D,from:T.Vector3,to:T.Vector3){
  bone.parent!.getWorldQuaternion(frame);
  rotation.setFromUnitVectors(from.normalize(),to.normalize());
  rotation.multiply(frame).premultiply(frame.invert());
  bone.quaternion.premultiply(rotation).normalize();
  bone.updateWorldMatrix(false,false);
}
function limb(upper:T.Object3D,lower:T.Object3D,end:T.Object3D,goal:T.Vector3,pole:T.Vector3){
  upper.getWorldPosition(a);lower.getWorldPosition(b);end.getWorldPosition(c);
  const u=a.distanceTo(b),v=b.distanceTo(c);
  if(u<.001||v<.001)return;
  const len=T.MathUtils.clamp(a.distanceTo(goal),Math.abs(u-v)+.0005,u+v-.0005);
  const projection=(len*len+u*u-v*v)/(2*len);
  d.subVectors(goal,a).normalize();
  bend.copy(pole).addScaledVector(d,-d.dot(pole)).normalize();
  joint.copy(a).addScaledVector(d,projection).addScaledVector(bend,Math.sqrt(Math.max(0,u*u-projection*projection)));
  align(upper,b.sub(a),aim.subVectors(joint,a));
  lower.getWorldPosition(b);end.getWorldPosition(c);
  align(lower,c.sub(b),aim.subVectors(goal,b));
}

export function pilotPose(actor:T.Group,boat:boolean,row:number,small:boolean){
  const bone=(n:string)=>actor.getObjectByName("mixamorig"+n);
  if(!bone("Hips"))return;
  const limbs=["Left","Right"].map((side,i)=>({
    s:i?-1:1, upper:bone(side+"Arm"),lower:bone(side+"ForeArm"),hand:bone(side+"Hand"),
    thigh:bone(side+"UpLeg"),shin:bone(side+"Leg"),foot:bone(side+"Foot")
  }));
  const pole=new T.Vector3(),goal=new T.Vector3();
  const k=small?.72:1;
  return (grip:(side:number,target:T.Vector3)=>void)=>{
    actor.updateWorldMatrix(true,false);
    for(const {s,upper,lower,hand,thigh,shin,foot} of limbs){
      if(thigh&&shin&&foot){
        goal.set(s*.122*k,boat?.29:.595,(boat?.52:.58)*k);
        actor.localToWorld(goal);
        pole.set(s*.08,1,.32).transformDirection(actor.matrixWorld);
        limb(thigh,shin,foot,goal,pole);
      }
      if(upper&&lower&&hand){
        grip(s,goal);
        pole.set(s*(boat?.77:.4),-1,row?-.18:-.08).transformDirection(actor.matrixWorld);
        limb(upper,lower,hand,goal,pole);
      }
    }
  };
}
