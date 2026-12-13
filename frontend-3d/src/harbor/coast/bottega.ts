import * as T from "three";
import { Batch, canvas, painted, random } from "./shared";

// Pairs of recessed panels and turned pilasters share one timber material.
// The grain runs along the longest axis, even for transoms and sills.
export function joinery(){
  const ctx=canvas(256),r=random(881);
  ctx.fillStyle="#efeadf";ctx.fillRect(0,0,256,256);
  for(let i=0;i<2400;i++){
    ctx.fillStyle=i%2?"#37180c1f":"#fffbec3a";
    ctx.fillRect(r()*256,r()*256,.45+1.4*r(),3+55*r());
  }
  const mat=new T.MeshStandardMaterial({map:painted(ctx),roughness:.59});
  mat.onBeforeCompile=s=>{
    s.vertexShader=s.vertexShader.replace("#include <uv_vertex>",`
      #include <uv_vertex>
      if(length(instanceMatrix[0].xyz)>length(instanceMatrix[1].xyz))vMapUv=vMapUv.yx;
    `);
  };
  return new Batch(new T.BoxGeometry(),mat);
}

// Enamel blades are meant to be read across the street as well as edge-on
// from an alley. Three original symbols share a texture and a single draw.
export function tradeMarks(){
  const ctx=canvas(768,256);
  for(let i=0;i<3;i++){
    ctx.save();ctx.translate(128+i*256,128);
    ctx.fillStyle=["#682c2c","#173f42","#193448"][i];
    ctx.beginPath();ctx.arc(0,0,126,0,Math.PI*2);ctx.fill();
    ctx.fillStyle=ctx.strokeStyle="#efc677";ctx.lineCap="round";ctx.lineJoin="round";
    for(const r of [119,108]){
      ctx.lineWidth=r===119?6:2;
      ctx.beginPath();ctx.arc(0,0,r,0,Math.PI*2);ctx.stroke();
    }
    for(const s of [-1,1])for(const a of [-.36,0,.36]){
      ctx.beginPath();ctx.arc(Math.sin(a)*90,s*Math.cos(a)*90,3.4,0,Math.PI*2);ctx.fill();
    }
    ctx.lineWidth=6;
    if(i===0){
      ctx.beginPath();ctx.moveTo(-35,-58);
      ctx.bezierCurveTo(-68,40,68,40,35,-58);ctx.closePath();ctx.stroke();
      ctx.beginPath();ctx.moveTo(-38,-18);ctx.quadraticCurveTo(0,-32,38,-20);
      ctx.bezierCurveTo(33,26,-33,26,-38,-18);ctx.fill();
      ctx.fillRect(-3,9,6,46);ctx.fillRect(-27,53,54,6);
    }else if(i===1){
      ctx.rotate(-.52);
      ctx.beginPath();ctx.ellipse(0,0,75,39,0,0,Math.PI*2);ctx.stroke();
      for(const k of [-1,0,1]){
        ctx.beginPath();ctx.moveTo(25*k-11,-16);ctx.quadraticCurveTo(25*k+6,-4,25*k+8,17);ctx.stroke();
      }
    }else{
      for(const sign of [1,-1]){
        ctx.save();ctx.scale(sign,1);ctx.beginPath();ctx.moveTo(0,49);ctx.lineTo(0,-37);
        ctx.quadraticCurveTo(22,-59,63,-45);ctx.lineTo(63,41);ctx.quadraticCurveTo(21,29,0,49);ctx.stroke();
        ctx.lineWidth=3;
        for(const y of [-25,-9,7]){
          ctx.beginPath();ctx.moveTo(13,y);ctx.quadraticCurveTo(30,y-9,49,y-4);ctx.stroke();
        }
        ctx.restore();
      }
    }
    ctx.restore();
  }
  const material=new T.MeshStandardMaterial({map:painted(ctx),metalness:.18,roughness:.37,side:T.DoubleSide});
  material.onBeforeCompile=s=>{
    s.vertexShader="attribute float trade;\n"+s.vertexShader.replace("#include <uv_vertex>",`
      #include <uv_vertex>
      vMapUv.x=(.5+(vMapUv.x-.5)*.96+trade)/3.;
    `);
  };
  const circle=new T.CircleGeometry(.5,32);
  const plates=new Batch(circle,material);
  const edge=new Batch(new T.CylinderGeometry(.5,.5,1,32,1,true),new T.MeshStandardMaterial({roughness:.36,metalness:.48}));
  const trades:number[]=[];
  return {
    add(x:number,y:number,z:number,a:number,kind:number){
      for(const side of [-1,1]){
        plates.add(x+Math.cos(a)*side*.024,y,z-Math.sin(a)*side*.024,.572,.572,1,0xffffff,a+side*Math.PI/2);
        trades.push(kind);
      }
      edge.add(x,y,z,.574,.049,.574,0xb89253,a,0,Math.PI/2);
    },
    finish(parent:T.Group){
      circle.setAttribute("trade",new T.InstancedBufferAttribute(new Float32Array(trades),1));
      plates.finish(parent,"Painted enamel · trades",false);
      edge.finish(parent,"Painted enamel · brass edge",false);
    }
  };
}
