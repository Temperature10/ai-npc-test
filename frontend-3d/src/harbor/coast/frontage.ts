// Metres from the original wall plane, never added to the collision map.
// The trim budget comes from the same snapshot as the walking collider.
export function shopDepth(trim:number){
  const glass=.056, deepest=.266+.012/2;
  return Math.min(1,Math.max(0,(trim-glass-.002)/deepest));
}

export function shutterOpening(wanted:number,width:number,y:number,trim:number){
  if(y>2.9)return wanted;
  const pivot=.10, face=.022, hinge=.041+.027/2;
  const room=Math.max(0,trim-pivot-face-hinge-.002);
  return Math.min(wanted,Math.asin(Math.min(1,room/width)));
}
