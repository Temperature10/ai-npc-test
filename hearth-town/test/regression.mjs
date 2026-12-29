import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import * as mc from '../../src/utils/mcdata.js';
import {lookup,info} from './plan.mjs';
import {begin,handle,invalidate,holdTorch} from './runtime.mjs';
const reg=createRequire(new URL('../../package.json',import.meta.url))('prismarine-registry')('1.21.6');
mc.useVersion('1.21.6');
const state=bag=>({reg,bag,table:true,sites:[[1,1,1]],timber:['oak_log']});
const goal=(id,n)=>({id,n,gather:false});
function mock(text,initial={},run=(bag)=>{}){
  const bag={...initial},calls=[];
  const agent={bot:{registry:reg,inventory:{items:()=>Object.entries(bag).filter(x=>x[1]>0).map(([name,count])=>({name,count}))},
    findBlocks:({matching})=>matching===reg.blocksByName.furnace.id?[{x:1,y:1,z:1},{x:2,y:1,z:1}]:[{x:1,y:2,z:3}]}};
  const t=begin(agent,text);
  const build=(name,params)=>({commandName:'!'+name,params});
  const api={mc,isAction:()=>true,stop:()=>false,build,run:async(a,c)=>{calls.push(c);return await run(bag,c,a)}};
  return {agent,calls,bag,go:(name,item='stick',count=4)=>handle(agent,t,build(name,{item,count}),api)};
}
test('recursive recipe and net target without consuming existing finished product',()=>{
 const s=state({oak_log:1,stick:4}),p=lookup(goal('stick',8),s,mc);
 assert.equal(p.next.product,'oak_planks');assert.deepEqual(s.bag,{oak_log:1,stick:4});
 assert.equal(p.steps.at(-1).batches,2);
});
test('alternative materials, multi-yield and split fuel recipes',()=>{
 assert.ok(lookup(goal('wooden_pickaxe',1),state({birch_planks:3,stick:2}),mc).next);
 assert.equal(info(goal('stick',1),state({oak_planks:3,stick:3}),mc).totalWithinProbe,7);
 assert.equal(lookup(goal('torch',8),state({stick:2,charcoal:1,coal:1}),mc).next.gain,4);
 assert.equal(lookup(goal('stick',6),state({oak_planks:4}),mc).next,undefined);
});
test('reserve smelting stock before choosing fuel',()=>{
 assert.ok(!lookup(goal('charcoal',1),state({oak_log:1}),mc).next);
 assert.equal(lookup(goal('charcoal',1),state({oak_log:1,oak_planks:1}),mc).fuel,'oak_planks');
 assert.equal(lookup(goal('charcoal',1),state({oak_log:3}),mc).next.name,'smeltItem');
 assert.equal(lookup({...goal('charcoal',1),gather:true},state({}),mc).next.params.num,2);
});
test('query mode cannot silently trigger production or other writing actions',async()=>{
 const x=mock('How many can be made?',{oak_planks:3,stick:3});
 assert.ok(JSON.parse((await x.go('recipeInfo')).observation).readOnly);
 assert.match((await x.go('produce')).observation,/READ_ONLY/);
 assert.match((await x.go('collectBlocks')).observation,/READ_ONLY/);
 assert.equal(x.calls.length,0);
});
test('legacy production commands cannot bypass mandatory lookup',async()=>{
 const x=mock('帮我做木棍',{oak_planks:2});
 for(const cmd of ['smeltItem','craftRecipe'])assert.match((await x.go(cmd)).observation,/USE_PRODUCE/);
 assert.equal(x.calls.length,0);
});
test('complete task after two locally verified actions, do not replay',async()=>{
 const x=mock('麻烦整点木棍吧',{oak_log:1},(bag,c)=>{
   if(c.params.recipe_name==='oak_planks'){bag.oak_log=0;bag.oak_planks=4}
   else {bag.oak_planks=0;bag.stick=8}
 });
 assert.ok((await x.go('produce','stick',8)).terminal);
 assert.equal(x.calls.length,2);
 assert.match((await x.go('produce','stick',8)).observation,/ALREADY_ATTEMPTED/);
});
test('invalidated task stops between actions',async()=>{
 const x=mock('做木棍',{oak_log:1},(bag,c,a)=>{bag.oak_planks=4;bag.oak_log=0;invalidate(a)});
 assert.ok((await x.go('produce')).terminal);assert.equal(x.calls.length,1);
});
test('only retry a different furnace without any change of materials',async()=>{
 for(const changed of [true,false]){
   let pass=0;
   const x=mock('烧一块木炭',{oak_log:2},(bag,c)=>{
     if(pass++===0){if(changed)bag.oak_log--;return 'Furnace disappeared'}
     bag.charcoal=1;bag.oak_log=0;
   });
   const r=await x.go('produce','charcoal',1);
   assert.equal(x.calls.length,changed?1:2);
   if(changed)assert.match(r.observation,/STEP_MISMATCH/);
   else assert.notDeepEqual(x.calls[0].params.furnace,x.calls[1].params.furnace);
 }
});
test('no recipe hands control to ReAct and no drilling into private data',async()=>{
 const x=mock('需要一些东西');
 assert.match((await x.go('produce','diamond_ore',1)).observation,/UNSUPPORTED/);
 assert.equal(x.calls.length,0);
});
test('reserve crafted torches from background auto-placement',async()=>{
 const x=mock('制作火把',{stick:1,coal:1},bag=>{bag.torch=4;bag.coal=0;bag.stick=0});
 assert.ok((await x.go('produce','torch',4)).terminal);assert.ok(holdTorch(x.agent.bot));
});
