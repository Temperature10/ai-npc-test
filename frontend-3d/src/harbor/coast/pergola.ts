import * as T from "three";
import { Batch, canvas, painted, random } from "./shared";
import { seaBreeze } from "./linen";

// Bougainvillea trained along the belt course. Each shoot owns several
// curved sprays, including a few unflowered tips drooping over the street.
function sprig(flower:boolean){
  const ctx=canvas(256);
  const rand=random(flower?713:1226);
  const leaf=(x:number,y:number,a:number,r:number,tint:string)=>{
    ctx.save();ctx.translate(x,y);ctx.rotate(a);ctx.scale(r,r);
    ctx.beginPath();ctx.moveTo(0,0);ctx.bezierCurveTo(-16,-4,-14,-28,0,-35);
    ctx.bezierCurveTo(12,-29,20,-10,0,0);ctx.fillStyle=tint;ctx.fill();
    ctx.strokeStyle="#eedfaf59";ctx.lineWidth=1.5;
    ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(0,-23);ctx.stroke();ctx.restore();
  };
  const tips=[];
  for(let k=0;k<13;k++){
    const a=k*2.4,len=41+rand()*56;
    const dx=Math.sin(a),dy=Math.cos(a),x=128+len*dx,y=128-len*dy;
    ctx.strokeStyle="#654534";ctx.lineWidth=3;
    ctx.beginPath();ctx.moveTo(128,128);ctx.lineTo(x,y);ctx.stroke();
    for(let i=0;i<7;i++){
      const t=rand();
      leaf(128+t*dx*len,128-t*dy*len,a+(i%2?1:-1)*(.37+.98*rand()),
        .53+rand()*.64,["#384924","#6a843f","#4e712c","#213e1e","#91a753"][i%5]);
    }
    if(flower&&k%3!==0)tips.push([x,y]);
  }
  for(const [x,y] of tips)for(let j=0;j<5;j++){
    const xx=x+rand()*29-16,yy=y+rand()*29-16;
    for(let i=0;i<3;i++)leaf(xx,yy,2.09*i+j,.36+rand()*.273,
      ["#b02652","#ea397b","#fe8f9e","#d33163","#a92258"][Math.floor(rand()*5)]);
    ctx.fillStyle="#fff2d5";ctx.fillRect(xx-1,yy-1,3,3);
  }
  return painted(ctx);
}

export function climbers(time:T.IUniform<number>){
  function tuft(flower:boolean){
    const mat=new T.MeshLambertMaterial({map:sprig(flower),side:T.DoubleSide,alphaTest:.41});
    mat.onBeforeCompile=s=>{
      s.uniforms.gust=time;
      s.vertexShader="uniform float gust;\n"+seaBreeze+s.vertexShader.replace("#include <begin_vertex>",`
        #include <begin_vertex>
        float wind=portWind(gust,instanceMatrix[3].xz);
        transformed.x+=(.5-position.y)*.034*wind;
        transformed.z+=.022*sin(gust*3.+position.x*3.7);
      `);
    };
    const g=new T.PlaneGeometry(1,1,3,3);
    const p=g.attributes.position;
    for(let i=0;i<p.count;i++)p.setZ(i,.112-.32*p.getX(i)**2-.21*p.getY(i)**2);
    g.computeVertexNormals();
    return new Batch(g,mat);
  }
  const leaf=tuft(false),blossom=tuft(true),rng=random(3906);
  const stem=new Batch(new T.CylinderGeometry(.36,.54,1,6),new T.MeshLambertMaterial());
  const sun=new T.Color();
  function trellis(p:T.Vector3,yaw:number,w:number){
    if(w<4||p.y<2.64||p.y>4.04||rng()>.48)return;
    const side=rng()<.5?1:-1;
    const nx=Math.sin(yaw),nz=Math.cos(yaw);
    const length=Math.min(w-.49,2.13+rng()*5.18);
    const point=(u:number,v:number,z:number)=>new T.Vector3(
      p.x+nz*u+nx*z,p.y+v,p.z-nx*u+nz*z);
    function connect(a:T.Vector3,b:T.Vector3,r:number){
      const d=b.clone().sub(a);
      const length=d.length();
      const rot=new T.Quaternion().setFromUnitVectors(T.Object3D.DEFAULT_UP,d.normalize());
      stem.matrix(new T.Matrix4().compose(a.clone().lerp(b,.5),rot,new T.Vector3(r,length+.012,r)),0x674623);
    }
    const at=(u:number)=>side*(w*.5-.29-u);
    let last=point(at(.01),-p.y,.124);
    for(let j=1;j<=8;j++){
      const t=j/8,next=point(at(.041*Math.sin(j*1.1)+.13*t**4),p.y*(t-1),.108+t*.13);
      connect(last,next,.063-t*.029);
      if(j===2||j===5||j===7){
        const tip=point(at(.176),p.y*(t-1)+.25,.193);
        connect(last,tip,.021);
        leaf.add(tip.x,tip.y,tip.z,.298,.474,.388,0xe8eee4,yaw,-.09,side*.47);
      }
      last=next;
    }
    const hue=[0xffd6df,0xc19bff,0xff9957,0xffffff][Math.floor(4*rng())];
    const steps=Math.ceil(length/.19);
    for(let j=0;j<steps;j++){
      const t=j/steps,u=at(.14+length*t);
      const height=.095+.134*Math.sin(t*5.62)+.043*Math.cos(t*14);
      const next=point(u,height,.197+.108*rng());
      connect(last,next,.032-t*.018);last=next;
      const trail=rng()<.198?2+Math.floor(rng()*4):0;
      for(let k=0;k<=trail;k++){
        const loc=point(u+k*.025*Math.sin(j),height-.164*k,.241+.164*rng());
        const size=(.52+.296*rng())*(1-.086*k-.18*t);
        const flowers=rng()<.58;
        sun.set(flowers?hue:0xffffff).multiplyScalar(.7+.57*rng());
        (flowers?blossom:leaf).add(loc.x,loc.y,loc.z,size,size,.68,sun,yaw+rng()*1.83-.915,rng()*.91-.43,rng()*3);
      }
    }
  }
  function windowBox(p:T.Vector3,yaw:number,index:number){
    const tint=[0xffcabe,0xff82b8,0xfde3ed][index];
    for(let j=0;j<11;j++){
      const u=(j-5)*.107;
      const loc=(out:number)=>new T.Vector3(p.x+Math.cos(yaw)*u+Math.sin(yaw)*out,p.y,p.z-Math.sin(yaw)*u+Math.cos(yaw)*out);
      const a=loc(.071);
      leaf.add(a.x,a.y-.033,a.z,.54,.51,.54,0xffffff,yaw+rng()-.5,rng()-.5,j);
      if(j%3===index)continue;
      const tip=loc(.164);
      const fall=j%4===index?3:1;
      for(let n=0;n<fall;n++){
        const size=.48-.063*n;
        blossom.add(tip.x,tip.y-n*.115,tip.z,size,size,.41,tint,yaw+rng()-.5,rng()-.51,j+n);
      }
    }
  }
  function finish(parent:T.Group){
    for(const [i,b] of [leaf,blossom,stem].entries())b.finish(parent,"Climbers · "+i,false,true);
  }
  return {trellis,windowBox,finish};
}
