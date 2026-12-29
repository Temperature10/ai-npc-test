// Candidate priority only. No actions, no access to the evaluator, task IDs or world truth.
const units={一:1,两:2,二:2,三:3,四:4,五:5,六:6,七:7,八:8,九:9,十:10};
const names=[
 [/原木|木头|logs?\b/i,/_(?:log|stem)$/],
 [/木板|planks?\b/i,/_planks$/],
 [/木棍|sticks?\b/i,/^stick$/],
 [/木炭|charcoal/i,/^charcoal$/],
 [/火把|torches?\b|torch\b/i,/torch$/],
 [/圆石|cobblestone/i,/^cobblestone$/],
 [/镐|pickaxe/i,/_pickaxe$/],
 [/铁锭|iron ingot/i,/^iron_ingot$/]
];
// Hints cover material classes; new item IDs also work through exact names or positive inventory deltas.
function hasCargo(clause,bag,acquired){
 const qty=clause.match(/(\d+|[一两二三四五六七八九十])\s*[件个份块根支把颗张瓶组条个锭]/u)?.[1];
 const n=units[qty]??Number(qty||1);
 if(!(n>0))return false;
 const known=names.find(([re])=>re.test(clause));
 return Object.entries(bag).some(([item,num])=>num>=n&&(known?known[1].test(item):
   clause.toLowerCase().includes(item.replaceAll('_',' '))||clause.includes(item)||acquired.has(item)));
}
export function rerank({visible,scores,base,agent,goal,progress:p,feedback,added}){
 const bag=Object.create(null);
 for(const t of agent.bot.inventory.items())bag[t.name]=(bag[t.name]||0)+t.count;
 p.acquired??=new Set();
 const increased=Object.keys(bag).filter(k=>p.bag&&bag[k]>(p.bag[k]||0));
 for(const k of increased)p.acquired.add(k);
 p.bag=bag;
 const last=p.lastAction;
 if(last==='goTo'&&/reached/i.test(feedback))p.arrived=true;
 if(last==='givePlayer'&&/received/i.test(feedback))p.delivered=true;
 const hints=new Map();
 function want(k,why){if(scores.some(row=>row.k===k))hints.set(k,why)}
 const blocked=/取消|别给|不(?:要|用|许|能)给|先保管|不要动手|只回答|只查询|只看|怎么|如何|cancel|do not give|how (to|do)/i.test(goal);
 const clause=goal.split(/[，。；,;\n]/).find(t=>/送来|送给|送到我|交给|递给|交付|给我带|给我\s*(?:\d+|[一两二三四五六七八九十])|bring me|give me|deliver/i.test(t));
 if(!blocked&&goal){
   if(clause&&!p.delivered&&!/如果|就把|才给|标记|否则|\bif\b/i.test(goal)&&hasCargo(clause,bag,p.acquired))
     want('givePlayer',p.arrived?'cargo+arrived':'cargo');
   if(/公仓|仓库|箱子|chest|barrel/i.test(goal)&&!/消失|did not open/i.test(feedback)){
     if(last==='viewChest'&&/chest contains|barrel contains/i.test(feedback)){
       if(/存进|存入|放进|放到|store|deposit/i.test(goal)&&Object.keys(bag).length)want('putInChest','inspected+stock');
       if(/取出|取\s*\d|拿出|retrieve|withdraw/i.test(goal))want('takeFromChest','inspected+withdraw');
     }else if(!last||last==='goTo')want('viewChest','storage');
   }
   if(/等待|等我|停留|\bwait\b/i.test(goal)&&p.arrived)want('stay','arrived');
   if(/修补|补一|修复|repair/i.test(goal)&&Object.keys(bag).length&&/:\s*air\b/i.test(feedback))want('placeHere','observed-gap');
   if(/烧制|烧好|熔炼|冶炼|炼好|木炭|smelt|charcoal/i.test(goal)&&
      Object.keys(bag).some(k=>/(_log|_stem|_ore|^raw_\w+)$/.test(k)))want('produce','smelt-input');
   if(/制作|合成|做一|做\s*\d|craft|木炭|charcoal/i.test(goal)){
     if(/not enough|do not have|insufficient|missing|you need/i.test(feedback))want('recipeInfo','deficit');
     else if(increased.length&&['collectBlocks','produce','takeFromChest'].includes(last))want('produce','gained-material');
   }
 }
 // Exchange only existing low-ranking, non-resident, non-search-pinned candidates.
 const swaps=[];
 const order=scores.map(v=>v.k).reverse();
 for(const [key,why] of hints){
   if(visible.has(key)||added.has(key))continue;
   const victim=order.find(k=>visible.has(k)&&!hints.has(k)&&!base.includes(k)&&!added.has(k));
   if(!victim)break;
   visible.delete(victim);visible.add(key);swaps.push({add:key,remove:victim,why});
 }
 return {last,increased,hints:[...hints.keys()],swaps};
}
