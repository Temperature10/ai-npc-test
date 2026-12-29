const count=(bag,id)=>bag[id]||0;
export function craftPlan(reg, bag, goal, amount, hasTable) {
  let visits=0;
  const cache=new Map();
  function recipes(id) {
    if(cache.has(id))return cache.get(id);
    const result=[];
    for(const r of reg.recipes[reg.itemsByName[id]?.id]||[]){
      const cells=r.ingredients||r.inShape?.flat()||[], need={};
      if(!cells.length||r.outShape||!r.result?.count)continue;
      let safe=true;
      for(const k of cells){
        if(k===null||k===-1)continue;
        const name=reg.items[k]?.name;
        if(!name){safe=false;break}
        need[name]=(need[name]||0)+1;
      }
      if(safe && Object.keys(need).length)
        result.push({need,yield:r.result.count,table:r.inShape ? r.inShape.length>2||r.inShape.some(row=>row.length>2) : cells.length>4});
    }
    cache.set(id,result);
    return result;
  }
  const top=recipes(goal);
  if(!top.length)return {reason:'合成表中没有这个物品的常规配方，需另查来源'};
  if(!top.some(r=>amount%r.yield===0))return {reason:'无法精确制作，每批产出 '+[...new Set(top.map(r=>r.yield))].join('/')+' 个'};
  function need(id,n,st,path,root=false) {
    if(!root){
      const use=Math.min(n,count(st.stock,id));
      st.stock[id]=count(st.stock,id)-use;
      n-=use;
      if(n===0)return st;
    }
    if(path.includes(id)||path.length>=9||++visits>384)return null;
    const opts=recipes(id).filter(r=>!root||n%r.yield===0);
    if(!opts.length){
      st.missing[id]=(st.missing[id]||0)+n; return st;
    }
    function rank(r){
      let cost=0;
      for(const [k,q] of Object.entries(r.need)){
        const gap=q*Math.ceil(n/r.yield)-count(st.stock,k);
        if(gap<=0)continue;
        const ready=recipes(k).some(s=>Object.entries(s.need).every(([x,m])=>count(st.stock,x)>=m*Math.ceil(gap/s.yield)));
        cost+=ready?1:10+gap;
      }
      return cost;
    }
    let best=null, quality=Infinity;
    for(const r of opts.sort((a,b)=>rank(a)-rank(b)).slice(0,16)){
      const batches=Math.ceil(n/r.yield);
      let next={stock:{...st.stock},missing:{...st.missing},steps:st.steps.slice()};
      for(const [k,q] of Object.entries(r.need)){
        next=need(k,q*batches,next,[...path,id]);
        if(!next)break;
      }
      if(!next)continue;
      next.stock[id]=count(next.stock,id)+batches*r.yield-n;
      next.steps.push({id,batches,need:r.need,produced:batches*r.yield,table:r.table});
      const score=Object.values(next.missing).reduce((s,a)=>s+a,0)*1000+next.steps.length;
      if(score<quality){best=next;quality=score}
      if(score<1000)break;
    }
    return best;
  }
  const plan=need(goal,amount,{stock:{...bag},missing:{},steps:[]},[],true);
  if(!plan)return {reason:'配方有环或超过本地展开预算，需另选路径'};
  const {steps,missing}=plan;
  const needsTable=steps.some(x=>x.table);
  if(needsTable&&!hasTable)missing.crafting_table=1;
  const first=steps[0];
  return {steps,missing,needsTable,...(!Object.keys(missing).length && first ? {next:{
    name:'craftRecipe',params:{recipe_name:first.id,num:first.batches},product:first.id,gain:first.produced
  }}:{})};
}
