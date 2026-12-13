// The world, dialogue and logs still use "player". Only the harbor's visuals
// have a different actor. Keep the original rig for the island and seat rotations.
import type { AnimationAction } from "three";

export const harborLead = "stelle";
export const harborLeadUrl = `/3d/assets/harbor/${harborLead}.glb`;
export function avatarAsset(id:string, harbor:boolean) {
  const lead = harbor && id === "player";
  return {
    skin: lead ? harborLead : id,
    url: lead ? harborLeadUrl : `/3d/assets/models/characters/${id}.glb`,
  };
}

// Sole offsets from the supplied 1.7 m rig sampled over the three animations.
// Blend with the mixer, so a change of gait never snaps the character vertically.
// Leave jump clearance during a running stride. Furniture has its own contact plane.
export function stelleFloor(actions:Record<string,AnimationAction>,height:number){
  const weight=(a?:AnimationAction)=>a?.isRunning() ? a.getEffectiveWeight() : 0;
  return height/1.7*(.023*weight(actions.Stand_and_Chat) -
    .026*weight(actions.Walking) - .016*weight(actions.Running));
}
