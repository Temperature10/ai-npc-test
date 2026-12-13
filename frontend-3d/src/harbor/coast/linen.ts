import * as T from "three";
import { Batch,canvas,painted,random } from "./shared";

// A common travelling gust. Seams are constrained and only hems can flap.
export const seaBreeze=`
  float portWind(float t,vec2 p){
    float phase=t*1.46+dot(p,vec2(.26,.174));
    return sin(phase)+.37*sin(phase*1.83+.6*sin(.52*t));
  }
`;

export function awningCloth(time:T.IUniform<number>){
  const g=new T.PlaneGeometry(1,1,54,10);
  const p=g.getAttribute("position"),uv=g.getAttribute("uv");
  for(let i=0;i<p.count;i++){
    const u=uv.getX(i),t=(1-uv.getY(i))*10;
    const k=Math.min(t/7,1),hem=Math.max(0,(t-7)/3);
    const fold=Math.sin(u*18*Math.PI);
    const y=-.37*k-.087*Math.sin(Math.PI*k)-.012*fold*fold-hem*(.16+.073*Math.abs(fold));
    p.setXYZ(i,u-.5,.185+y,.035+1.27*k+.043*hem+.013*hem*fold);
    uv.setY(i,hem);
  }
  g.computeVertexNormals();
  const tex=canvas(1024,256),rng=random(918);
  tex.fillStyle="#fbf2de";tex.fillRect(0,0,1024,256);
  for(let i=0;i<39000;i++){
    tex.fillStyle=i%2?"#54362b16":"#ffede024";
    tex.fillRect(rng()*1024,rng()*256,.9,2+rng()*7);
  }
  const mat=new T.MeshStandardMaterial({map:painted(tex),side:T.DoubleSide,roughness:.94});
  mat.onBeforeCompile=s=>{
    s.uniforms.gust=time;
    s.vertexShader="uniform float gust; varying vec2 vSail;\n"+seaBreeze+s.vertexShader.replace("#include <begin_vertex>",`
      #include <begin_vertex>
      vSail=uv;
      vec2 anchor=instanceMatrix[3].xz;
      float wind=portWind(gust,anchor+position.x);
      transformed.z+=uv.y*(wind*.04+sin(6.*gust+uv.x*17.)*.014);
      transformed.y+=uv.y*.009*sin(4.*gust+13.*uv.x);
      vMapUv.y=position.z*.62+uv.y*.13;
    `);
    s.fragmentShader="varying vec2 vSail;\n"+s.fragmentShader.replace("#include <color_fragment>",`
      float stripe=smoothstep(-.065,.065,cos(9.*3.14159265*(vSail.x-.5)));
      diffuseColor.rgb*=mix(vColor.rgb,vec3(.97,.929,.843),stripe);
      diffuseColor.rgb*=1.-.18*smoothstep(.95,.98,vSail.y);
    `);
  };
  return new Batch(g,mat);
}

export function flags(town:T.Group,time:T.IUniform<number>){
  const sails=town.getObjectByName("Striped linen, rigging and hulls") as T.Mesh<T.BufferGeometry,T.MeshStandardMaterial>;
  const g=sails.geometry,p=g.getAttribute("position");
  const fly=new Float32Array(p.count);
  // Only animate the free corner on a tall, triangular pennant. The umbrella
  // and boat sails are batched with them and must stay attached to their ribs.
  for(let i=0;i<p.count;i+=3){
    if(p.getY(i)>4.42 && p.getX(i)<-12 && p.getY(i)-p.getY(i+2)>.62 &&
       Math.abs(p.getY(i)-p.getY(i+1))<.36)fly[i+2]=1;
  }
  g.setAttribute("flutter",new T.BufferAttribute(fly,1));
  sails.material.onBeforeCompile=s=>{
    s.uniforms.gust=time;
    s.vertexShader="uniform float gust; attribute float flutter;\n"+seaBreeze+s.vertexShader.replace("#include <begin_vertex>",`
      #include <begin_vertex>
      float wind=portWind(gust,position.xz);
      transformed.xz-=flutter*(vec2(.126,.194)*wind+vec2(.041,.032)*sin(gust*5.14+position.x));
      transformed.y+=flutter*.047*wind*wind;
    `);
  };
}
