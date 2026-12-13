import * as T from "three";
import { random, SUN } from "./shared";
import type { RainMirror } from "./rain";

const tau=2*Math.PI, level=.662, reach=2.08, lip=1.17;
const finish=`
  #include <tonemapping_fragment>
  #include <colorspace_fragment>
`;

// A fluid particle advances linearly in time. The arc's vertical speed changes
// with gravity. The mesh narrows where the current accelerates.
function streams(time:T.IUniform<number>) {
  const positions:number[]=[],flow:number[]=[],indices:number[]=[];
  const rnd=random(1628);
  function add(a:number,spill:boolean){
    const rows=spill?24:42, sides=spill?8:12;
    const drift=.019+.199*rnd(), area=.018+.112*rnd()**1.55;
    const fall=.48+.57*rnd(), curl=(rnd()-.5)*.069;
    const speed=2.29+.143*Math.sin(a*17);
    for(let i=0;i<=rows;i++){
      const t=i/rows,x=spill?lip-.054+(drift+.07)*t+.034*Math.sin(t*4.1):.48+(reach-.48)*t;
      const y=spill?1.74-.125*t-.992*t*t:2+speed*t-(speed+1.37)*t*t;
      const slope=spill?0:Math.atan2(speed-2*(speed+1.37)*t,reach-.48);
      const width=spill?area*(1-.49*t+.09*Math.sin(a*19+6*t)):.038/Math.sqrt(1+Math.abs(1.48-4.67*t)*.49);
      const bend=spill?curl*t*t:0;
      for(let j=0;j<=sides;j++){
        const theta=j*tau/sides,c=Math.cos(theta),s=Math.sin(theta);
        const r=x+(spill?.016*fall*c*(1-.6*t)+.006*Math.sin(9*t+a*32): -width*c*Math.sin(slope));
        const spread=width*s+bend;
        positions.push(Math.sin(a)*r+spread*Math.cos(a),y+(spill?0:width*c*Math.cos(slope)),
                       Math.cos(a)*r-spread*Math.sin(a));
        flow.push(t,theta,a,spill?1:0);
        const k=positions.length/3-1;
        if(i&&j)indices.push(k-sides-2,k-sides-1,k,k-sides-2,k,k-1);
      }
    }
  }
  for(let i=0;i<8;i++)add(i*tau/8,false);
  // Water leaves low spots in the lip in uneven fans, with little threads
  // between them. Reserve clear gaps through which the stone stays visible.
  for(let i=0;i<21;i++){
    const a=(i+.18+.64*rnd())*tau/21;
    add(a,true);
    if(i%3===1)add(a+.073,true);
  }
  const g=new T.BufferGeometry();
  g.setAttribute("position",new T.Float32BufferAttribute(positions,3));
  g.setAttribute("flow",new T.Float32BufferAttribute(flow,4));
  g.setIndex(indices);
  const mat=new T.ShaderMaterial({uniforms:{time,solar:{value:SUN}},transparent:true,depthWrite:false,
    side:T.DoubleSide,forceSinglePass:true,
    vertexShader:`
      uniform float time;
      attribute vec4 flow;
      varying vec4 q;
      varying vec3 wp;
      void main(){
        q=flow;
        float u=flow.x-time*mix(1.154,1.96+.19*sin(flow.z*39.),flow.w);
        float a=flow.z;
        float swell=sin(63.*u+14.*a)+.58*sin(149.*u+flow.y*3.+a);
        vec3 p=position;
        p.xz+=vec2(cos(a),-sin(a))*swell*(.0007+flow.x*flow.x*.014);
        p.xz+=vec2(sin(a),cos(a))*(sin(u*87.+a*31.+flow.y*3.)*.005+.016*sin(time*3.7+a*12.)*flow.w)*flow.x;
        p.x+=.011*flow.x*flow.x*sin(time*2.2+a);
        p.y+=sin(29.*u+27.*a)*flow.x*.013;
        wp=(modelMatrix*vec4(p,1.)).xyz;
        gl_Position=projectionMatrix*viewMatrix*vec4(wp,1.);
      }`,
    fragmentShader:`
      uniform vec3 solar;
      uniform float time;
      varying vec4 q;
      varying vec3 wp;
      void main(){
        float u=q.x-time*mix(1.154,1.96+.19*sin(q.z*39.),q.w);
        float stripe=sin(q.y*7.+q.z*49.+sin(42.*u+q.y*3.));
        float breakup=sin(281.*u+8.*q.y+q.z*9.)*sin(113.*u+q.y*6.);
        float glint=.5+.5*sin(4.*q.y+1.4*stripe+1.1*breakup+12.*u+q.z);
        vec3 n=normalize(cross(dFdx(wp),dFdy(wp)));
        vec3 view=normalize(cameraPosition-wp);
        float rim=pow(1.-abs(dot(n,view)),2.);
        float air=smoothstep(.31,1.,q.x);
        vec3 reflected=reflect(-view,n);
        float sky=smoothstep(-.36,.73,reflected.y+stripe*.15);
        float sun=pow(max(0.,dot(reflected,solar)),54.);
        float shine=pow(glint,12.)+.29*rim+4.4*sun;
        // Small compressed glints along the fan, then isolated beads.
        shine+=.34*pow(max(0.,stripe),10.)*air;
        vec3 water=mix(vec3(.007,.043,.053),vec3(.52,.785,.86),sky);
        water+=shine*vec3(1.72,1.86,1.94)+air*.24;
        float alpha=.122+.44*shine+.122*air+.195*rim+.045*glint;
        float thread=sin(6.*q.y+sin(q.z*61.+22.*u)+sin(7.*u));
        alpha*=mix(1.,.59+.37*stripe+.32*thread,q.w);
        alpha*=1.-.94*smoothstep(.28,.83,breakup)*air;
        alpha*=1.-q.w*.72*smoothstep(.56,.91,q.x)*smoothstep(-.35,.12,thread);
        gl_FragColor=vec4(water,clamp(alpha,.025,.98));
        `+finish+`
      }`
  });
  const mesh=new T.Mesh(g,mat);
  mesh.renderOrder=9;
  return mesh;
}

// Fold into one eighth of the circle to measure the distance to the nearest
// impact. High frequency caustics drift over the submerged ceramic tiles.
function basin(time:T.IUniform<number>,mirror:RainMirror){
  const {lagoon,lagoonVP,reflecting}=mirror;
  const mat=new T.ShaderMaterial({uniforms:{time,reach:{value:reach},lagoon,lagoonVP,reflecting},
    vertexShader:`
      uniform float time,reach;
      varying vec3 pos;
      varying vec3 wp;
      void main(){
        pos=position;
        float r=length(pos.xz);
        float angle=mod(atan(pos.x,pos.z)+.392699,.785398)-.392699;
        float d=length(vec2(sin(angle)*r,cos(angle)*r-reach));
        vec3 raised=position;
        raised.y+=.019*cos(d*31.-time*8.)*exp(-3.12*d)
                 +.006*sin(19.*r-time*5.+pos.x)*exp(-2.*abs(r-1.34));
        wp=(modelMatrix*vec4(raised,1.)).xyz;
        gl_Position=projectionMatrix*viewMatrix*vec4(wp,1.);
      }`,
    fragmentShader:`
      uniform float time,reach,reflecting;
      uniform sampler2D lagoon;
      uniform mat4 lagoonVP;
      varying vec3 pos;
      varying vec3 wp;
      float hash(vec2 x){
        vec3 p=fract(vec3(x.xyx)*.1031);
        p+=dot(p,p.yzx+33.33);
        return fract((p.x+p.y)*p.z);
      }
      void main(){
        vec2 p=pos.xz;
        float r=length(p);
        float a=mod(atan(p.x,p.y)+.392699,.785398)-.392699;
        float d=length(vec2(sin(a)*r,cos(a)*r-reach));
        float phase=atan(p.x,p.y);
        float inner=abs(r-1.286-.069*sin(phase*7.)-.039*cos(phase*18.));
        vec2 w=vec2(sin(p.y*29.+sin(p.x*8.+time*2.)-time*4.)+cos(35.*p.x-time*2.),
                    cos(p.x*37.+sin(p.y*18.-time*3.))+sin(22.*p.y+time*2.6));
        float hit=sin(54.*d-10.*time+w.y*.83)*exp(-3.1*d);
        float fall=sin(47.*inner-time*7.+w.x)*exp(-5.*inner);
        float ring=cos(31.*d-8.*time+.372*w.y)*exp(-2.46*d);
        float wave=.66*hit+.51*fall+.103*(w.x+w.y)+.49*ring;

        // Looking obliquely through clear water shifts the apparent floor.
        vec3 view=normalize(cameraPosition-wp);
        vec2 floorUv=p*14.5+w*.064+wave*.32-vec2(dot(view.xz,vec2(-.605,-.797)),dot(view.xz,vec2(.797,-.605)))*.84;
        vec2 cell=abs(fract(floorUv)-.5);
        float line=smoothstep(.41,.5,max(cell.x,cell.y));
        vec3 tiles=mix(vec3(.009,.126,.129),vec3(.034,.281,.253),hash(floor(floorUv)));
        float band=abs(length(floor(floorUv))-27.6);
        if(band<1.2 || band>2.75&&band<3.8)tiles=mix(tiles,vec3(.32,.316,.149),.7);
        tiles=mix(tiles,vec3(.42,.57,.47),line*.13);
        vec2 u=p*16.+w*1.23+2.3*wave;
        float caustics=sin(u.x+cos(u.y*1.63+time))+cos(u.y+sin(u.x-time*.76));
        tiles+=vec3(.16,.29,.22)*pow(max(0.,1.-abs(caustics)),5.);
        tiles*=.4+.53*smoothstep(.79,1.76,r);
        tiles*=1.-.66*smoothstep(2.28,2.46,r);
        vec3 n=normalize(vec3(w.x*.036+wave*.116,1.,w.y*.039+ring*.13));
        vec3 ray=reflect(-view,n);
        float horizon=clamp(dot(n,view),0.,1.);
        float f=.086+.756*pow(1.-horizon,3.);
        vec3 env=mix(vec3(.041,.105,.083),vec3(.38,.64,.75),smoothstep(-.05,.42,ray.y));
        // Reuse the harbour reflection as a distant directional probe.
        // Suppress it near the central plinth and outside the mirror frustum.
        if(reflecting<.5){
          vec4 clip=lagoonVP*vec4(ray,0.);
          vec2 uv=.5+.5*clip.xy/max(clip.w,.001);
          vec2 edge=min(uv,1.-uv);
          float amount=smoothstep(.005,.097,min(edge.x,edge.y))*smoothstep(.86,1.38,r)*step(.01,clip.w);
          vec3 reflected=texture2D(lagoon,clamp(uv,.002,.998)).rgb;
          env=mix(env,min(reflected,vec3(1.77)),amount*.82);
        }
        vec3 col=mix(tiles,env,f);
        col+=vec3(1.72)*smoothstep(.51,.94,.56*wave+w.y*.14);
        col+=vec3(.94,.97,.98)*smoothstep(.17,.68,d)*(1.-smoothstep(.14,.68,d))*
            1.65*pow(max(0.,cos(31.*d-time*8.+w.x*.33)),5.);
        col+=vec3(3.6,3.33,2.75)*pow(max(0.,dot(ray,normalize(vec3(.74,.76,.98)))),163.);
        float froth=max(1.-smoothstep(.032,.32,d),(.68-.68*smoothstep(.0,.17,inner))*(.68+.32*sin(phase*24.+w.y)));
        float bubble=hash(floor(p*127.+w*1.7));
        col=mix(col,vec3(.85,.96,1.02),clamp(froth*(.49+bubble*.72+.23*w.y),0.,1.));
        gl_FragColor=vec4(col,1.);
        `+finish+`
      }`});
  const geo=new T.RingGeometry(.78,2.475,144,39);
  geo.rotateX(-Math.PI/2);
  const pool=new T.Mesh(geo,mat);pool.position.y=level;
  const upper=new T.Mesh(new T.RingGeometry(.29,1.147,80,12).rotateX(-Math.PI/2),mat);
  upper.position.y=1.729;
  return [pool,upper];
}

// One instanced quad draw for both spray and detached droplets. The shader
// evaluates independent ballistic paths instead of uploading positions per tick.
function spray(time:T.IUniform<number>) {
  const rand=random(497), particles:number[]=[];
  for(let i=0;i<960;i++){
    const kind=Math.floor(i/8)%4;
    particles.push((i%8)*tau/8,rand(),rand(),kind);
  }
  const plane=new T.PlaneGeometry();
  const g=new T.InstancedBufferGeometry();
  g.setIndex(plane.index);
  g.setAttribute("position",plane.attributes.position);
  g.setAttribute("uv",plane.attributes.uv);
  g.setAttribute("seed",new T.InstancedBufferAttribute(new Float32Array(particles),4));
  g.instanceCount=particles.length/4;
  g.boundingSphere=new T.Sphere(new T.Vector3(0,1.38,0),3.1);
  const m=new T.ShaderMaterial({
    transparent:true,depthWrite:false,uniforms:{time,reach:{value:reach},level:{value:level}},
    vertexShader:`
      uniform float time,reach,level;
      attribute vec4 seed;
      varying vec2 coord;
      varying float alpha;
      void main(){
        float t=fract(time*(1.66+seed.z*1.57)+seed.y);
        float dir=seed.z*248.;
        float life=.12+.46*seed.z;
        float a=seed.x;
        float y=level+4.905*life*life*t*(1.-t);
        float r=reach;
        if(seed.w==1.){a=seed.y*6.283;r=1.334;}
        vec2 p=vec2(sin(a),cos(a))*r+vec2(sin(dir),cos(dir))*(.02+t*.255)*(.36+seed.y);
        if(seed.w==2.){
          t=fract(time*1.15+seed.y);
          r=.48+1.6*t;
          y=2.+2.34*t-3.71*t*t+.096*t*sin(dir);
          p=vec2(sin(a),cos(a))*r+vec2(cos(a),-sin(a))*(.046+.033*t)*sign(sin(dir));
        }
        vec4 eye=modelViewMatrix*vec4(p.x,y,p.y,1.);
        float size=.005+.017*fract(579.*seed.z);
        eye.xy+=position.xy*size*vec2(.74,1.04+.98*abs(2.*t-1.));
        coord=uv*2.-1.;
        alpha=(.39+.58*seed.z)*smoothstep(.0,.12,t)*(1.-smoothstep(.79,1.,t));
        gl_Position=projectionMatrix*eye;
      }`,
    fragmentShader:`
      varying vec2 coord;
      varying float alpha;
      void main(){
        float d=dot(coord,coord);
        float glare=pow(max(0.,1.-length(coord-vec2(-.26,.28))),4.);
        vec3 tint=mix(vec3(.27,.505,.54),vec3(.85,.96,1.),smoothstep(.01,.58,d));
        gl_FragColor=vec4(tint+glare*5.,alpha*(1.-smoothstep(.52,1.,d)));
        `+finish+`
      }`
  });
  const mesh=new T.Mesh(g,m);mesh.renderOrder=10;
  return mesh;
}

export function runningWater(parent:T.Group,mirror:RainMirror){
  const time={value:0};
  const foam=spray(time),jets=streams(time);
  parent.add(...basin(time,mirror),jets,foam);
  return (seconds:number,camera:T.Camera,detail:number)=>{
    time.value=seconds;
    const d=camera.position.distanceToSquared(parent.position);
    foam.visible=d<(30*detail)**2;
    foam.geometry.instanceCount=d>16**2 ? 264 : detail<.8 ? 608 : 960;
    jets.visible=d<(78*detail)**2;
  };
}
