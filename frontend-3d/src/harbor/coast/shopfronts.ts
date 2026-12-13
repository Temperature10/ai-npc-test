import * as T from "three";
import { shopDepth } from "./frontage";
import { joinery, tradeMarks } from "./bottega";
import { awningCloth } from "./linen";
import { Batch, canvas, painted, random } from "./shared";

// One atlas and draw for the hand-lettered fascia boards. The lettering is
// attached to the building in metres and remains readable with the HUD hidden.
const names=["GELATERIA","TRATTORIA","CAFFÈ DEL PORTO","PANIFICIO",
             "OSTERIA","VINI DI LIGURIA","LIBRERIA","CARTOLERIA"];
function signs(){
  const ctx=canvas(1024,1024);
  for(let i=0;i<8;i++){
    const y=i*128;
    ctx.fillStyle=["#164545","#7a3522","#253845","#524330"][i%4];ctx.fillRect(0,y,1024,128);
    ctx.strokeStyle="#ceaa6d";ctx.lineWidth=3;ctx.strokeRect(15,y+10,994,108);
    ctx.fillStyle="#ffe5b4";ctx.font="bold 66px Georgia, serif";ctx.textAlign="center";
    ctx.letterSpacing="10px";
    ctx.fillText(names[i],512,y+87,834);
    for(const x of [64,960]){
      ctx.beginPath();ctx.arc(x,y+64,6,0,Math.PI*2);ctx.fill();
    }
  }
  const mat=new T.MeshLambertMaterial({map:painted(ctx)});
  mat.onBeforeCompile=s=>{
    s.vertexShader="attribute float row;\n"+s.vertexShader.replace("#include <uv_vertex>",`
      #include <uv_vertex>
      vMapUv.y=(vMapUv.y*.97+.015+7.-row)/8.;
    `);
  };
  const g=new T.PlaneGeometry();
  const batch=new Batch(g,mat);
  const rows:number[]=[];
  return {batch,rows,finish(parent:T.Group){
    g.setAttribute("row",new T.InstancedBufferAttribute(new Float32Array(rows),1));
    batch.finish(parent,"Enamel signs",false);
  }};
}

export function shopfronts(parent:T.Group, panes:T.InstancedMesh, shutters:T.InstancedMesh, time:T.IUniform<number>, recesses:Set<number>,trimDepth:number,hidden:Set<number>) {
  const relief=shopDepth(trimDepth);
  const wood=joinery(),discs=tradeMarks();
  const glazed=new Map<number,number>();
  const retired=new Set<number>(),marked:T.Vector3[]=[];
  const neighbours:{at:T.Vector3;kind:number}[]=[];
  const rand=random(3369);
  const labels=signs();
  const brass=new Batch(new T.BoxGeometry(),new T.MeshStandardMaterial({metalness:.25,roughness:.57}));
  const linen=awningCloth(time);
  const pos=new T.Vector3(),q=new T.Quaternion(),size=new T.Vector3(),m=new T.Matrix4();
  const street=new Map<string,number>();
  const key=(p:T.Vector3)=>[p.x,p.y,p.z].map(x=>Math.round(10*x)).join("/");
  for(let i=0;i<shutters.count;i+=2){
    shutters.getMatrixAt(i,m);pos.setFromMatrixPosition(m);
    shutters.getMatrixAt(i+1,m);pos.lerp(new T.Vector3().setFromMatrixPosition(m),.5);
    // The shutter hinge plane sits 44 mm in front of the glazing.
    pos.x-=m.elements[8]*.044;pos.z-=m.elements[10]*.044;
    street.set(key(pos),i);
  }
  for(let i=0;i<panes.count;i++){
    if(hidden.has(i))continue;
    panes.getMatrixAt(i,m);m.decompose(pos,q,size);
    if(pos.y>1.81)continue;
    const door=size.x>1.27;
    if(!door&&!street.has(key(pos)))continue;
    const a=Math.atan2(m.elements[8],m.elements[10]),dx=Math.cos(a),dz=Math.sin(a);
    const front=pos.x>-49 && pos.x<94 && pos.z>-29 && pos.z<63;
    // Group by wall plane. Adjacent bays share the same name and fabric.
    const id=Math.round(Math.abs(Math.sin(Math.round((pos.x*dz+pos.z*dx)*2))*7714));
    const showcase=!door&&recesses.has(i)&&(i%3===1||i%7===0);
    if(!door&&!showcase && rand()>(front ? .34 : .11))continue;
    const w=Math.min(2.33,size.x*1.97), y=Math.max(2.55,pos.y+size.y/2+.24);
    const panel=(batch:Batch,u:number,v:number,h:number,width:number,height:number,depth:number,
      color:number,pitch=0)=>batch.add(pos.x+dx*u+dz*v,h,pos.z-dz*u+dx*v,width,height,depth,color,a,pitch);
    if(door){
      // Project a gilded sign above the opening. Keep the original canvas
      // untouched on retail bays, and let both sides read down the alley.
      const signY=Math.min(2.84,pos.y+size.y*.5+.42);
      panel(brass,0,.061,signY,w*.935,.328,.104,0x433426);
      panel(labels.batch,0,.117,signY,w*.90,.279,1,0xffffff);
      labels.rows.push(id%8);
      for(const sign of [-1,1]){
        const u=sign*(size.x/2+.256);
        panel(brass,u,.16,2.575,.052,.054,.35,0x1f2929);
        panel(brass,u,.315,2.487,.096,.139,.096,0x303733);
        panel(brass,u,.315,2.406,.268,.072,.264,0x24403b);
        panel(brass,u,.315,2.233,.188,.283,.181,0xffd998);
        panel(brass,u,.315,2.081,.214,.057,.207,0x32352c);
        for(const d of [-1,1])panel(brass,u+d*.088,.406,2.225,.021,.284,.023,0x29372f);
      }
      continue;
    }
    if(showcase){
      // Give neighbouring shops distinct trades. The enamel pictogram, stock,
      // sign and fabric all come from the same choice.
      const type=(id+Math.floor((pos.x*dx-pos.z*dz)/8)+i)%3;
      let kind=(type+3)%3;
      const adjacent=neighbours.filter(shop=>shop.at.distanceToSquared(pos)<4.3**2);
      for(let k=0;k<2&&adjacent.some(shop=>shop.kind===kind);k++)kind=(kind+1)%3;
      neighbours.push({at:pos.clone(),kind});
      const row=[5,3,6+(id%2)][kind];
      const pigment=[0x6c3331,0x20443d,0x243d4a][kind],gold=0xd7ae66;
      const apron=[0x964a40,0x426855,0x3f6577][kind];
      const pair=street.get(key(pos))!;
      retired.add(pair);retired.add(pair+1);
      glazed.set(i,kind);
      const top=pos.y+.5*size.y,bottom=pos.y-.5*size.y;
      const span=Math.min(size.x*1.79,size.x+.78),header=top+.197;
      const sill=bottom-.022;
      const head=Math.max(2.58,top+.42);
      const fw=(span-size.x)*.5;
      const dark=0x212622;
      const flush=(b:Batch,u:number,d:number,y:number,w:number,h:number,thickness:number,color:number)=>
        panel(b,u,d*relief,y,w,h,thickness*relief,color);
      flush(wood,0,.074,.5*bottom,span,bottom,.182,pigment);
      flush(wood,0,.179,.11,span+.034,.17,.074,dark);
      flush(wood,0,.19,sill,span+.073,.096,.14,pigment);
      flush(brass,0,.266,sill+.032,span+.072,.013,.012,gold);
      for(const s of [-1,1]){
        const u=s*(size.x+fw)*.5;
        flush(wood,u,.054,top*.5,fw,top,.191,pigment);
        flush(wood,u,.165,top*.5,fw*.77,top-.16,.064,pigment);
        flush(wood,u,.204,top*.5,fw*.52,top-.361,.024,dark);
        flush(wood,u,.22,top*.5,fw*.445,top-.39,.032,pigment);
        for(const t of [-1,1])flush(brass,u+t*fw*.365,.205,top*.5,.011,top-.21,.009,gold);
        for(const v of [.158,top-.089]){
          flush(wood,u,.16,v,fw+.078,.176,.167,pigment);
          flush(brass,u,.169,v+.054,fw+.084,.019,.176,gold);
        }
        const b=s*size.x*.243;
        flush(wood,b,.181,bottom*.54,size.x*.452,bottom*.53,.05,dark);
        flush(wood,b,.214,bottom*.54,size.x*.417,bottom*.466,.045,pigment);
        flush(wood,s*size.x*.492,.005,pos.y,.048,size.y,.139,pigment);
        flush(brass,s*size.x*.471,.064,pos.y,.012,size.y,.016,gold);
      }
      panel(wood,0,.1,top-.022,span,.091,.2,pigment);
      panel(wood,0,.085,header,span+.036,.345,.242,pigment);

      panel(wood,0,.089,header+.201,span+.131,.079,.357,pigment);
      panel(brass,0,.275,header+.189,span+.125,.015,.016,gold);
      // Leave some shop signs uncovered and avoid placing a blade at
      // every bay. All projecting hardware clears a standing player.
      const blade=!marked.some(p=>p.distanceToSquared(pos)<5.45**2);
      const canopy=!blade && (front||i%4===1);
      if(blade){
        marked.push(pos.clone());
        const u=span*.5+.015,h=Math.max(header+.73,3.027);
        panel(brass,u,.047,h-.074,.069,.322,.114,dark);
        panel(brass,u,.57,h,.041,.048,1.14,dark);
        panel(brass,u,1.14,h,.077,.081,.072,gold);
        panel(brass,u,.33,h-.11,.031,.034,.583,dark,-.401);
        for(const t of [-1,1])panel(brass,u,.777+t*.155,h-.114,.017,.216,.022,gold);
        discs.add(pos.x+dx*u+dz*.777,h-.421,pos.z-dz*u+dx*.777,a,kind);
      }else if(canopy){
        panel(linen,0,.094,head,span+.149,1,.87,apron);
        for(const t of [-1,1])panel(brass,t*(span*.5-.047),.661,head-.103,.027,.023,1.17,dark,.157);
      }
      if(canopy){
        panel(wood,0,1.329,head-.268,span*.829,.236,.051,pigment);
        panel(labels.batch,0,1.361,head-.268,span*.814,.215,1,0xffffff);
      }else{
        panel(labels.batch,0,.212,header,span-.045,.28,1,0xffffff);
      }
      labels.rows.push(row);
      continue;
    }
    const tint=[0xe8c498,0xc0654b,0x347973,0xe6d0a4,0xad5142,0x4e817d,0xe1a78a,0xe8c080][id%8];
    panel(linen,0,0,y,w,1,1,tint);
    panel(brass,0,1.289,y-.197,w,.028,.027,0x866342);
    for(const s of [-1,1])panel(brass,s*(w/2-.12),.64,y-.145,.024,.025,1.35,0x574734,.055);
    if(rand()>.31){
      panel(brass,0,1.348,y-.254,w*.77,.24,.044,0x634832);
      panel(labels.batch,0,1.373,y-.254,w*.75,.217,1,0xffffff);
      labels.rows.push(id%8);
    }
  }
  // Compact only the locally created shutter instances. A zero scale
  // would leave singular transforms when the louvres are decomposed.
  let slot=0;
  const tint=new T.Color();
  for(let i=0;i<shutters.count;i++){
    if(retired.has(i))continue;
    if(slot!==i){
      shutters.getMatrixAt(i,m);shutters.setMatrixAt(slot,m);
      shutters.getColorAt(i,tint);shutters.setColorAt(slot,tint);
    }
    slot++;
  }
  shutters.count=slot;
  wood.finish(parent,"Botteghe · timber");
  discs.finish(parent);
  labels.finish(parent);
  brass.finish(parent,"Shopfront · bronze");
  linen.finish(parent,"Shopfront · linen");
  return glazed;
}
