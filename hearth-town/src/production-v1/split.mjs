// Post-freeze offline candidate. Not loaded by either game agent in production-v1.
// Limit work to 16 output batches. Plan using one batch at a time in a shadow bag,
// consuming intermediate resources and accounting for leftovers across batches.
import {craftPlan} from './recipe.mjs';

export function splitPlan(reg,bag,id,n,table) {
  const recipes=reg.recipes[reg.itemsByName[id]?.id]||[];
  const yields=new Set(recipes.map(r=>r.result?.count));
  const unit=recipes[0]?.result?.count;
  if(recipes.length<2||yields.size!==1||!unit||n%unit||n<2*unit||n>16*unit)
    return craftPlan(reg,bag,id,n,table);
  const shadow={...bag},steps=[];
  let next=null;
  for(let left=n;left>0;left-=unit){
    const part=craftPlan(reg,shadow,id,unit,table);
    // A complete plan must exist before any action is proposed.
    if(!part.next)return craftPlan(reg,bag,id,n,table);
    for(const step of part.steps){
      for(const [k,q] of Object.entries(step.need)){
        const remaining=(shadow[k]||0)-q*step.batches;
        if(remaining<0)return {reason:'insufficient inventory after reservation'};
        shadow[k]=remaining;
      }
      shadow[step.id]=(shadow[step.id]||0)+step.produced;
      steps.push(step);
    }
    next??=part.next;
  }
  if((shadow[id]||0)-(bag[id]||0)!==n)return {reason:'inconsistent net output'};
  return {steps,next,missing:{},needsTable:steps.some(s=>s.table)};
}
