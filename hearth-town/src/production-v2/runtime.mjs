// Client-side production gateway. The only dependency on an LLM is its ordinary command.
import fs from 'node:fs';
import path from 'node:path';
import {lookup,info,summarize} from './plan.mjs';

const turns=new WeakMap(),running=new WeakMap();
const trace=(kind,details={})=>{
 if(process.env.HEARTH_TRACE)fs.appendFileSync(path.join(process.env.HEARTH_TRACE,'production.jsonl'),
   JSON.stringify({at:Date.now(),kind,...details})+'\n');
};
const qty=(bag,name)=>bag[name]||0;
const key=bag=>JSON.stringify(Object.entries(bag).sort(([a],[b])=>a.localeCompare(b)));
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const params={
 item:{type:'ItemName',description:'Minecraft ID of the finished product, not the ingredient.'},
 count:{type:'int',domain:[1,64,'[]'],description:'NEW output units, not batches. Do not include existing stock.'},
 method:{type:'string',optional:true,default:'auto',description:'auto, crafting or smelting. Use auto unless the player specified a method.'}
};
const unavailable=async()=> 'This entry requires a player turn.';
export const definitions=[
 {name:'!produce',params,description:'Execute an explicit production order. Checks recipes, batches, materials and available facilities, performs intermediate steps, then verifies actual output. One final product only.',perform:unavailable},
 {name:'!recipeInfo',params,description:'Read only. Check crafting, smelting, inventory and possible amounts without acting. Use count=1 for general questions.',perform:unavailable}
];
export const hidden=new Set(['!craftRecipe','!smeltItem','!getCraftingPlan']);
export const instruction=[
 'Production policy: When asked to make, craft, cook or smelt, FIRST call produce with the FINAL output item ID and requested NEW unit count, even from scratch. It can gather permitted wood, handle prerequisites and locate existing facilities. Do not guess recipes or announce completion before evidence.',
 'For recipe questions, capacities or hypothetical orders use recipeInfo only, then answer. If forbidden, ambiguous, contradictory or zero quantity, clarify without acting. No extra text is needed before production calls. Obey the latest instruction, including cancellations. For other actions use normal tools.'
].join(' ');
export function invalidate(agent){turns.delete(agent.bot)}
export function begin(agent,text) {
 if(!text)return null;
 const q=text.replace(/\s/g,'');
 const sites=Array.from(q.matchAll(/[（(](-?\d+)[，,](-?\d+)[，,](-?\d+)[）)]/g),m=>m.slice(1).map(Number));
 // Safety vetoes, not an item or recipe recognizer. The LLM supplies item, quantity and operation.
 const read=/(?:只|仅)(?:查(?:询)?|看)配方|只答|只说|只回答|别动手|不要动手|[不别]操作|不许操作|怎么[做烧合炼]|如何[做烧合炼]|能做几|够不够|要多久|我(?:刚才|已经)|我自己(?:烧|做)|取消|别做了|(?:做|烧|炼|成)(?:0|零)(?:[个支块根把份]|$)/.test(q);
 const forbid=/只用|只许|只准|现有|身上|背包|(?:不|别|禁止|勿)[^。，]{0,6}(?:砍|采|挖|收集|破坏)|保留/.test(q);
 const gather=!sites.length&&!forbid&&/从零|空手|自己找|自行采|可以采|去砍|允许采/.test(q);
 const more=/接着|再给|再交|完成后|做好后|做好之后|然后|交付|交给|送给|送来|给到/.test(q);
 const t={read,sites,gather,more,seen:new Set(),completed:new Set(),noRetry:false,attempts:0};
 turns.set(agent.bot,t);
 trace('turn',{read,sites,gather,more});
 return t;
}
export function inventory(bot){
 const stock={};for(const it of bot.inventory.items())stock[it.name]=qty(stock,it.name)+it.count;
 return stock;
}
export function holdTorch(bot){const t=turns.get(bot);return !!(t?.read||t?.reserveTorch)}
export function active(bot){return !!running.get(bot)}
export function tree(bot,block) {
 if(!block?.name?.endsWith('_log'))return false;
 for(let i=1;i<=14;i++){
   const pos=block.position.offset(0,i,0),next=bot.blockAt(pos)?.name;
   if(next===block.name)continue;
   const leaves=block.name.replace(/_log$/,'_leaves');
   return next===leaves&&[[1,0],[-1,0],[0,1],[0,-1]].some(([x,z])=>bot.blockAt(pos.offset(x,0,z))?.name===leaves);
 }
 return false;
}
export function canCollect(bot,block){
 return !active(bot)||!block?.name?.endsWith('_log')||tree(bot,block);
}
export function validStep(bot) {
 const run=running.get(bot);
 return !run||(run.valid()&&key(run.bag)===key(inventory(bot)));
}
export function fuel(bot,original) {
 const run=running.get(bot);
 if(!run?.fuel)return original;
 return bot.inventory.items().find(i=>i.name===run.fuel&&i.count>=run.units);
}
function observe(bot,t,excluded,goal){
 const reg=bot.registry;
 const find=(matching,maxDistance,count)=>matching?bot.findBlocks({matching,maxDistance,count}):[];
 const coords=p=>[p.x,p.y,p.z];
 const furnace=reg.blocksByName.furnace.id,table=reg.blocksByName.crafting_table.id;
 const permitted=t.sites.length?t.sites.filter(p=>bot.blockAt(bot.entity.position.clone().set(...p))?.name==='furnace'):
   find(furnace,64,6).map(coords);
 const sites=permitted.filter(p=>!excluded.has(p.join(',')));
 const bag=inventory(bot),timber=[];
 if(goal.gather){
   const ids=Object.keys(reg.blocksByName).filter(n=>n.endsWith('_log')).map(n=>reg.blocksByName[n].id);
   for(const pos of find(ids,64,96)){
     const block=bot.blockAt(pos);
     if(block&&!timber.includes(block.name)&&tree(bot,block))timber.push(block.name);
   }
 }
 return {reg,bag,sites,table:!!find(table,16,1).length,timber};
}
const direct=new Set(['!craftRecipe','!smeltItem']);
function response(reason,data={}){
 trace('fallback',{reason});
 return {observation:JSON.stringify({code:reason,...data}).slice(0,2000)};
}
function stopText(reason,data={}) {
 trace('stop',{reason,...data});
 return {terminal:true,reply:reason};
}
export async function handle(agent,t,cmd,api) {
 const bot=agent.bot, {mc,run,build,stop,isAction}=api;
 const name=cmd.commandName,p=cmd.params||{};
 const valid=()=>!!t&&turns.get(bot)===t&&!stop();
 if(t&&!valid())return {terminal:true};
 const query=name==='!recipeInfo'||name==='!getCraftingPlan';
 if(direct.has(name))return response('USE_PRODUCE',{message:'No action. Call produce with final output and NEW unit count. For questions use recipeInfo.'});
 if(!query&&name!=='!produce'){
   if(t?.read&&isAction(name)&&name!=='!stop')return response('READ_ONLY',{message:'No execution allowed. Answer or clarify.'});
   if(t?.sites.length&&name==='!clearFurnace')return response('NOT_AUTHORIZED');
   return null;
 }
 const goal={id:p.item??p.item_name,n:p.count??p.num??1,method:p.method||'auto',gather:!query&&!!t?.gather};
 if(!['auto','smelting','crafting'].includes(goal.method))return response('INVALID_METHOD');
 if(!valid())return response('NO_ACTIVE_PLAYER_ORDER');
 if(query) {
   // A recipe question cannot be promoted to a write within the same user turn.
   t.read=true;
   const answer=info(goal,observe(bot,t,new Set(),goal),mc);
   trace('read',{goal,method:answer.method,reason:answer.reason});
   return {observation:JSON.stringify(answer).slice(0,2000)};
 }
 if(t.read)return response('READ_ONLY',{message:'No production. Resolve the question or clarify.'});
 if(!Object.hasOwn(bot.registry.itemsByName,goal.id)||!Number.isInteger(goal.n)||goal.n<1||goal.n>64)return response('INVALID_TARGET');
 if(t.noRetry||t.completed.has(goal.id))return response('ALREADY_ATTEMPTED',{bag:inventory(bot),message:'No repeat. Check state or ask player.'});
 if(goal.id==='torch')t.reserveTorch=true;
 const start=qty(inventory(bot),goal.id),excluded=new Set();
 trace('order',{goal,start});
 // Always resolve recipes BEFORE dispatch. The LLM cannot declare a recipe or energy cost.
 for(;t.attempts<10&&valid();){
   const state=observe(bot,t,excluded,goal),left=start+goal.n-qty(state.bag,goal.id);
   if(left<=0)break;
   const requested={...goal,n:left};
   const plan=lookup(requested,state,mc),next=plan.next;
   trace('lookup',{goal:requested,method:plan.method,reason:plan.reason,next,missing:plan.missing,bag:state.bag});
   if(!next){
     if(plan.reason==='NO_AUTHORIZED_FURNACE'&&t.sites.length)
        return stopText(excluded.size?'指定熔炉消失或已被占用，没有继续投料，请确认可用的炉子。':'已看不到可用的指定熔炉，停止烧制。');
     return response(plan.reason||'UNSUPPORTED',{...summarize(requested,state,plan),message:'No further local action. Respect original permissions. Find a different allowed route or tell the player what is missing. Never repeat the unchanged step.'});
   }
   const command=build(next.name,next.params);
   if(command.error)return response('UNSUPPORTED_ARGUMENT',{message:command.error});
   const signature=key(state.bag)+JSON.stringify(next);
   if(t.seen.has(signature))return response('NO_PROGRESS',{bag:state.bag});
   if(!valid())return {terminal:true};
   if(key(inventory(bot))!==key(state.bag))return response('STATE_CHANGED');
   t.seen.add(signature);t.attempts++;
   trace('local',{method:plan.method,step:t.attempts,next});
   running.set(bot,{...plan,bag:state.bag,valid});
   let result;
   try{result=await run(agent,command)}
   catch(e){trace('exception',{type:e.name});t.noRetry=true;return response('ACTION_INTERRUPTED',{bag:inventory(bot)})}
   finally{running.delete(bot)}
   const after=inventory(bot),gain=qty(after,next.product)-qty(state.bag,next.product);
   trace('receipt',{product:next.product,gain,bag:after});
   if(!valid())return {terminal:true};
   if(gain!==next.gain){
     if(next.name==='smeltItem'&&key(after)===key(state.bag)&&/Furnace disappeared|Occupied furnace/i.test(String(result))){
       excluded.add(next.params.furnace.block_loc.join(','));
       trace('skipSite',{pos:next.params.furnace.block_loc});continue;
     }
     if(gain||key(after)!==key(state.bag))t.noRetry=true;
     return response('STEP_MISMATCH',{actual:gain,expected:next.gain,bag:after,detail:String(result||'').slice(-240),message:'Check state before acting. Do not repeat consumption.'});
   }
   if(qty(after,goal.id)-start===goal.n)break;
 }
 if(!valid())return {terminal:true};
 const bag=inventory(bot),now=qty(bag,goal.id);
 if(now-start!==goal.n)return response('BUDGET_OR_POSTCONDITION',{bag});
 t.completed.add(goal.id);trace('done',{goal,start,now,steps:t.attempts});
 const receipt={item:goal.id,added:now-start,now,bag};
 if(t.more)return {observation:JSON.stringify({produced:true,...receipt,message:'Only production completed. Check remaining player request.'})};
 return {terminal:true,reply:'已新做 '+(now-start)+' 个 '+goal.id+'，我背包里现在共 '+now+' 个。'};
}
