import * as T from "three";
import { seaBreeze } from "./linen";
import { Batch, canvas, painted, random } from "./shared";

// Scatter leaf-bearing twigs on curved patches instead of placing a single
// flat cutout across the entire crown. Keep the hill atlas for distant trees.
export function boughs(time:{value:number}) {
  const ctx=canvas(384),rand=random(8841);
  for(let j=0;j<62;j++){
    const a=j*2.4, length=20+rand()**.49*146;
    const dx=Math.cos(a),dy=Math.sin(a);
    ctx.beginPath();ctx.moveTo(192,192);
    ctx.lineTo(192+length*dx,192+length*dy);
    ctx.lineWidth=1.8;ctx.strokeStyle="#665131";ctx.stroke();
    for(let i=0;i<17;i++){
      const r=length*(.29+.78*rand()),s=(rand()-.5)*55;
      const x=192+dx*r+dy*s,y=192+dy*r-dx*s;
      const lum=85+114*rand()+r*.49-(y-192)*.27;
      ctx.save();ctx.translate(x,y);ctx.rotate(a+rand()*2.8-1.4);
      ctx.scale(.36+.63*rand(),.53+.6*rand());
      ctx.beginPath();ctx.moveTo(-13,0);ctx.quadraticCurveTo(-2,-10,15,0);
      ctx.quadraticCurveTo(-4,11,-13,0);ctx.fillStyle=`rgb(${lum},${lum},${lum*.91})`;ctx.fill();
      ctx.fillStyle="#ffffff34";ctx.fillRect(-12,-.8,21,1);ctx.restore();
    }
  }
  const tex=painted(ctx);
  const geo=new T.BufferGeometry();
  const positions:number[]=[],normals:number[]=[],uv:number[]=[],indices:number[]=[];
  for(let k=0;k<10;k++){
    const yaw=2.4*k,pitch=(rand()-.52)*2.2;
    const side=new T.Vector3(Math.cos(yaw),0,-Math.sin(yaw));
    const dir=new T.Vector3(Math.sin(yaw)*Math.cos(pitch),Math.sin(pitch),Math.cos(yaw)*Math.cos(pitch));
    const rise=new T.Vector3().crossVectors(dir,side);
    const center=dir.clone().multiplyScalar(k===0?.03:.225+.057*Math.sin(k*4.4));
    for(let i=0;i<=3;i++)for(let j=0;j<=3;j++){
      const u=i/3-.5,v=j/3-.5;
      const p=center.clone().addScaledVector(dir,.041-.42*(u*u+v*v));
      p.addScaledVector(side,u*.765).addScaledVector(rise,v*.71);
      const n=p.clone().add(new T.Vector3(0,.203,0)).normalize();
      positions.push(p.x,p.y,p.z);normals.push(n.x,n.y,n.z);uv.push(u+.5,v+.5);
      const l=positions.length/3-1;
      if(i&&j)indices.push(l-5,l-1,l,l-5,l,l-4);
    }
  }
  geo.setAttribute("position",new T.Float32BufferAttribute(positions,3));
  geo.setAttribute("normal",new T.Float32BufferAttribute(normals,3));
  geo.setAttribute("uv",new T.Float32BufferAttribute(uv,2));geo.setIndex(indices);
  const mat=new T.MeshLambertMaterial({map:tex,side:T.DoubleSide,alphaTest:.38});
  mat.onBeforeCompile=s=>{
    s.uniforms.breeze=time;
    s.vertexShader="uniform float breeze;\n"+seaBreeze+s.vertexShader.replace("#include <begin_vertex>",`
      #include <begin_vertex>
      vec3 center=instanceMatrix[3].xyz;
      float phase=dot(center.xz,vec2(.34,.51))+position.y*1.6+breeze*1.42;
      vColor.rgb*=mix(vec3(.54,.62,.59),vec3(1.21,1.16,.92),smoothstep(-.34,.38,position.y));
      transformed.x+=.012*portWind(breeze,center.xz)+.006*sin(phase*1.79+position.z*5.);
      transformed.y+=.005*sin(phase*2.1+position.x*4.);
    `);
    // Preserve the outward crown normal on both sides of the leaves.
    s.fragmentShader=s.fragmentShader.replace("#include <normal_fragment_begin>",`
      #include <normal_fragment_begin>
      normal*=faceDirection;
    `).replace("#include <opaque_fragment>",`
      outgoingLight+=diffuseColor.rgb*vec3(.25,.294,.245);
      #include <opaque_fragment>
    `);
  };
  return new Batch(geo,mat);
}

// Street trees share one crooked tapered limb, with knots and longitudinal
// grooves in bark space. Even fine forks stay in the trunk draw call.
export function grove(){
  const ctx=canvas(256,512),rng=random(187);
  ctx.fillStyle="#978778";ctx.fillRect(0,0,256,512);
  for(let i=0;i<2200;i++){
    const x=256*rng(),y=rng()*550-48,w=.3+3*rng(),h=6+77*rng();
    ctx.lineWidth=w;ctx.strokeStyle=["#4336278c","#dcc69861","#67553ba8","#352a2254"][i%4];
    ctx.beginPath();ctx.moveTo(x,y);
    ctx.bezierCurveTo(x+3,y+h*.3,x-2,y+h*.64,x+4*rng()-2,y+h);ctx.stroke();
  }
  const geo=new T.CylinderGeometry(.295,.5,1,9,6);
  const p=geo.attributes.position;
  for(let i=0;i<p.count;i++){
    const f=.5+p.getY(i),a=Math.atan2(p.getZ(i),p.getX(i));
    const r=(1+.089*Math.sin(4*a+f*3))*(1+.16*Math.pow(1-f,9));
    p.setX(i,p.getX(i)*r+.175*Math.sin(6.283*f));
    p.setZ(i,p.getZ(i)*r+.061*Math.sin(3.14*f));
  }
  geo.computeVertexNormals();
  const tex=painted(ctx);
  tex.wrapT=T.RepeatWrapping;tex.repeat.y=1.6;
  const wood=new Batch(geo,new T.MeshLambertMaterial({map:tex}));
  const rand=random(531);
  function limb(a:T.Vector3,b:T.Vector3,w:number,tint=0xc1b5a3){
    const d=b.clone().sub(a),length=d.length();
    const q=new T.Quaternion().setFromUnitVectors(T.Object3D.DEFAULT_UP,d.normalize());
    wood.matrix(new T.Matrix4().compose(a.clone().lerp(b,.5),q,new T.Vector3(w,length+.011,w)),tint);
  }
  return {
    trunk(x:number,z:number,y:number,diameter:number){
      const foot=new T.Vector3(x,-.073,z);
      const fork=new T.Vector3(x+(rand()-.5)*.41,y*(.407+rand()*.169),z+(rand()-.5)*.41);
      const crown=fork.clone().lerp(new T.Vector3(x,y,z),.62);
      limb(foot,fork,diameter);
      limb(fork,crown,diameter*.72,0xa29682);
      for(let k=0;k<5;k++){
        const a=k*2.4+.5*rand();
        limb(new T.Vector3(x+Math.cos(a)*diameter*.82,-.083,z+Math.sin(a)*diameter*.82),
          foot.clone().lerp(fork,.154+rand()*.14),diameter*.55,0x918973);
      }
      return {foot,fork,crown};
    },
    fork(tree:{foot:T.Vector3;fork:T.Vector3;crown:T.Vector3},x:number,y:number,z:number,r:number){
      const start=tree.fork.clone().lerp(rand()>.53?tree.foot:tree.crown,rand()*.312);
      const end=new T.Vector3(x,y,z);
      const elbow=start.clone().lerp(end,.42+.23*rand());
      elbow.x+=.91*(rand()-.5);elbow.z+=.86*(rand()-.5);
      elbow.y-=.33*rand();
      const knot=start.clone().lerp(elbow,.58);
      knot.y-=.123;
      knot.x+=(rand()-.5)*.32;knot.z+=(rand()-.5)*.46;
      limb(start,knot,r);limb(knot,elbow,r*.83);limb(elbow,end,r*.61,0x938672);
      for(const side of [-1,1]){
        const tip=end.clone();
        tip.x+=side*(rand()*.69+.22);
        tip.y+=rand()*.51-.37;tip.z+=rand()-.5;
        const v=elbow.clone().lerp(tip,.46);
        v.x+=rand()*.33-.15;v.y-=rand()*.19;
        limb(elbow,v,r*.45);limb(v,tip,r*.31,0x8b8371);
      }
    },
    finish(parent:T.Group){wood.finish(parent,"Trunks · gnarled olive")}
  };
}
