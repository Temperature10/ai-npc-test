// No language matching or side effects. All input is public registry data and an observed world snapshot.
import {craftPlan} from '../production-v1/recipe.mjs';
import {splitPlan} from '../production-v1/split.mjs';

const entries=Object.entries;
const count=(stock,k)=>stock[k]||0;
const blocked=(reason,extra={})=>({reason,...extra});
const step=(name,params,product,gain)=>({name,params,product,gain});
const known=(reg,k)=>typeof k==='string'&&Object.hasOwn(reg.itemsByName,k);
const craftRecipes=(reg,k)=>reg.recipes[reg.itemsByName[k]?.id]||[];

// furnace recipes are absent from registry.recipes. Resolve outputs to vanilla inputs;
// upstream Mineflayer smelting accepts input IDs and chooses a single fuel stack.
const furnaceSource={steak:'beef',cooked_chicken:'chicken',cooked_cod:'cod',cooked_mutton:'mutton',
 cooked_porkchop:'porkchop',cooked_rabbit:'rabbit',cooked_salmon:'salmon',stone:'cobblestone',brick:'clay_ball'};
function sources(id,s,mc) {
  const raw=furnaceSource[id]||mc.getItemSmeltingIngredient(id);
  if(id!=='charcoal')return raw && known(s.reg,raw)&&mc.isSmeltable(raw)?[raw]:[];
  return [...new Set([...Object.keys(s.bag).filter(k=>k.endsWith('_log')&&s.bag[k]>0)
      .sort((a,b)=>s.bag[b]-s.bag[a]),...(s.timber||[]),'oak_log'])].filter(k=>known(s.reg,k)&&k.endsWith('_log'));
}
export function fuelChoice(stock,input,n,id,mc) {
  const options=[];
  for(const [k,amount] of entries(stock)){
    if(k===id||!(k.endsWith('_log')||k.endsWith('_planks')||['coal','charcoal','coal_block','blaze_rod'].includes(k)))continue;
    const heat=mc.getFuelSmeltOutput(k);
    if(!(heat>0))continue;
    const units=Math.ceil(n/heat);
    if(amount-(input===k?n:0)>=units)options.push({fuel:k,units,waste:heat*units-n,rank:k===input?2:k.endsWith('_log')?1:0});
  }
  return options.sort((a,b)=>a.rank-b.rank||a.waste-b.waste)[0];
}
function smelting(goal,s,mc){
  const {id,n}=goal,stock=s.bag;
  const choices=sources(id,s,mc).map(input=>{
    const fuel=fuelChoice(stock,input,n,id,mc);
    const need=n+(fuel?0:input.endsWith('_log')?Math.ceil(n/mc.getFuelSmeltOutput(input)):0);
    const gap=Math.max(0,need-count(stock,input));
    const missing=gap?{[input]:gap}:{};
    if(!fuel&&!input.endsWith('_log'))missing.fuel=1;
    return {input,missing,amount:n,...(fuel||{}),gap,score:gap+(missing.fuel||0)*64};
  });
  if(!choices.length)return blocked('NO_SMELTING_SOURCE');
  const opt=choices.sort((a,b)=>a.score-b.score)[0],loc=s.sites[0];
  const details={...opt,facility:'furnace',observedSites:s.sites,occupied:'unknown'};
  if(!loc)return blocked('NO_AUTHORIZED_FURNACE',details);
  if(opt.gap||!opt.fuel)return blocked('MISSING_MATERIAL',details);
  return {...details,next:step('smeltItem',{item_name:opt.input,num:n,furnace:{block_loc:loc}},id,n)};
}
function crafting(goal,s) {
  const {reg,bag,table}=s, {id,n}=goal;
  const base=craftPlan(reg,bag,id,n,table);
  const plan=base.next?base:splitPlan(reg,bag,id,n,table);
  if(!plan.steps)return blocked(plan.reason||'UNKNOWN_RECIPE');
  const details={missing:plan.missing,facility:plan.needsTable?'crafting_table':null,steps:plan.steps};
  if(!plan.next)return blocked(plan.missing?.crafting_table?'NO_WORKBENCH':'MISSING_MATERIAL',details);
  const first=plan.steps[0];
  if(entries(first.need).some(([k,q])=>count(bag,k)<q*first.batches))return blocked('INVALID_RESERVATION',details);
  return {...details,next:plan.next};
}
// A narrow leaf planner. Only reachable dependencies on observed, permitted timber.
function gathering(plan,goal,s) {
  const gaps=entries(plan.missing||{});
  if(!goal.gather||plan.reason!=='MISSING_MATERIAL'||gaps.length!==1)return null;
  const [type,num]=gaps[0];
  if(!type.endsWith('_log')||!s.timber?.includes(type)||num<1||num>8)return null;
  return step('collectBlocks',{type,num},type,num);
}
export const planners=Object.freeze({crafting,smelting,gathering});
export function lookup(goal,s,mc) {
  if(!known(s.reg,goal.id)||!Number.isSafeInteger(goal.n)||goal.n<1||goal.n>64)return blocked('INVALID_TARGET');
  const methods=[];
  if(craftRecipes(s.reg,goal.id).length)methods.push('crafting');
  if(sources(goal.id,s,mc).length)methods.push('smelting');
  if(!methods.length)return blocked('UNSUPPORTED_SOURCE');
  const order=goal.method&&goal.method!=='auto'?methods.filter(x=>x===goal.method):methods;
  if(!order.length)return blocked('UNAVAILABLE_METHOD',{methods});
  const choices=order.map(method=>({method,...planners[method](goal,s,mc)}));
  const result=choices.find(x=>x.next)||choices.find(x=>x.method==='smelting'&&x.input&&s.bag[x.input])||choices[0];
  const gather=(!result.next)&&planners.gathering(result,goal,s);
  if(gather)return {...result,reason:undefined,method:'gathering',parent:result.method,next:gather};
  return result;
}
export function summarize(goal,state,plan) {
  const {method,reason,facility,missing,input,amount,fuel,units,steps,observedSites,methods}=plan;
  return {output:goal.id,newUnits:goal.n,alreadyHave:count(state.bag,goal.id),method,methods,reason,facility,missing,
    input,amount,fuel,units,visibleFurnaces:observedSites,steps:steps?.slice(0,9),bag:state.bag};
}
export function info(goal,state,mc) {
  const readOnly={...goal,gather:false},plan=lookup(readOnly,state,mc);
  const answer=summarize(readOnly,state,plan);
  if(plan.method==='crafting'){
    const opts=craftRecipes(state.reg,goal.id);
    const batch=[...new Set(opts.map(r=>r.result?.count).filter(n=>n>0))];
    answer.batchSizes=batch;
    // Multiple yields can coexist (e.g. different stick recipes). Test each batch size.
    let max=0;
    for(const b of batch) {
      for(let n=b;n<=Math.min(64,16*b);n+=b) {
        if(!lookup({...readOnly,n},state,mc).next)break;
        max=Math.max(max,n);
      }
    }
    answer.feasibleNewWithinProbe=max;
    answer.totalWithinProbe=answer.alreadyHave+max;
    answer.probeLimits=batch.map(b=>Math.min(64,16*b));
  }
  return {...answer,readOnly:true,executed:false};
}
