import * as T from "three";
import { canvas,painted,random } from "./shared";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

// Small oil paintings hung in the three bays, sampled only on the rear
// and side walls. Each canvas has a different silhouette and evening sky.
function seascapes(){
  const ctx=canvas(1152,256),rand=random(1672);
  for(let k=0;k<3;k++){
    ctx.save();ctx.translate(384*k,0);ctx.beginPath();ctx.rect(0,0,384,256);ctx.clip();
    const sky=ctx.createLinearGradient(0,0,0,256);
    for(const [i,c] of [[0,["#546a89","#8198ae","#647c88"][k]],[.59,["#eea466","#ead6b8","#c5886c"][k]],[.6,"#849d9d"],[1,"#254861"]] as const)sky.addColorStop(i,c);
    ctx.fillStyle=sky;ctx.fillRect(0,0,384,256);
    for(let i=0;i<4;i++){
      ctx.fillStyle=["#777282","#5d6f74","#4a6055","#354549"][i];
      ctx.beginPath();ctx.moveTo(0,158);
      for(let x=0;x<=384;x+=4){
        const y=53+x*.28+17*i+22*Math.sin(x*.027+i+k)+rand()*5;
        ctx.lineTo(x,Math.min(155,y));
      }
      ctx.lineTo(384,158);ctx.fill();
    }
    for(let j=0;j<11;j++){
      ctx.fillStyle=["#ba784a","#d7b07a","#824c36","#db9e6d"][j%4];
      const h=14+rand()*28;
      ctx.fillRect(j*15,159-h,14,h);
    }
    for(let i=0;i<7;i++){
      const x=47+rand()*284,y=172+rand()*69,s=.27+.89*rand();
      ctx.fillStyle="#c4ad8d";ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x+4,y-54*s);ctx.lineTo(x+22*s,y-3);ctx.fill();
      ctx.fillStyle="#372c28";ctx.fillRect(x-7,y,35*s,4*s);
    }
    for(let j=0;j<622;j++){
      ctx.fillStyle=j%2?"#ffe5bb28":"#192e3723";ctx.fillRect(rand()*384,rand()*99+157,rand()*26,2);
    }
    ctx.restore();
  }
  return painted(ctx);
}

// The eleven curved lights share two draw calls. All lengths in metres.
// Intersect a room in the local window frame so looking up reveals a ceiling
// and walking past the mullions changes what's visible on the back wall.
export function archedGlass(hall:boolean){
  const openings:T.BufferGeometry[]=[];
  function pane(x:number,floor:number,top:number,r:number,z:number,sill:number,id:number){
    const arch=new T.Shape(),h=top-floor;
    arch.moveTo(-r,sill);arch.lineTo(r,sill);arch.lineTo(r,h-r);
    arch.absarc(0,h-r,r,0,Math.PI,false);arch.closePath();
    const g=new T.ShapeGeometry(arch,12);
    const p=g.attributes.position,settings=[];
    for(let i=0;i<p.count;i++)settings.push(r,h,id);
    g.setAttribute("bay",new T.Float32BufferAttribute(settings,3));
    g.translate(x,floor,z);
    openings.push(g);
  }
  if(hall){
    for(const k of [-1,1])pane(2.653*k,4.851,7.833,.433,.171,.018,11+k);
  }else{
    for(const k of [-1,0,1]){
      pane(3.363*k,.084,3.061,1.031,.007,.781,1+k);
      pane(3.327*k,3.861,6.285,.713,-.006,.781,4+k);
      pane(3.327*k,7.018,9.311,.713,-.006,.021,7+k);
    }
  }
  const pictures=seascapes();
  const mat=new T.ShaderMaterial({
    uniforms:{pictures:{value:pictures}},
    vertexShader:`
      attribute vec3 bay;
      varying vec3 dims,eye;
      varying vec2 st;
      void main(){
        vec4 world=modelMatrix*vec4(position,1.);
        eye=(cameraPosition-world.xyz)*mat3(modelMatrix);
        dims=bay;st=uv;
        gl_Position=projectionMatrix*viewMatrix*world;
      }`,
    fragmentShader:`
      varying vec3 dims,eye;
      varying vec2 st;
      uniform sampler2D pictures;
      float rect(vec2 p,vec2 r){
        vec2 d=abs(p)-r;
        return 1.-smoothstep(-.006,.006,max(d.x,d.y));
      }
      void main(){
        vec3 view=normalize(eye);
        vec2 slope=-view.xy/max(view.z,.12);
        float r=dims.x,h=dims.y,seed=dims.z;
        bool lobby=seed<2.5;
        float side=r+.67,ceiling=h+.27;
        vec2 hit=(vec2(sign(slope.x)*side,slope.y>0.?ceiling:0.)-st)/(slope+vec2(.00001));
        float wall=min(2.8,min(hit.x,hit.y));
        vec2 q=st+slope*wall;
        vec2 tile=vec2(wall+q.x,q.y);
        vec3 room=vec3(.156,.087,.046)*(.51+.22*sin(seed*2.1));
        if(hit.y<min(hit.x,2.8)){
          room*=1.35;
          room*=1.-.51*rect(vec2(mod(q.x+.25,.5)-.25,0.),vec2(.054,1.));
        }else{
          vec2 art=vec2(hit.x<2.8?wall-1.5:q.x,q.y-h*.535);
          room*=.89+.09*cos(tile.x*34.);
          room=mix(room,vec3(.215,.111,.039),rect(art,vec2(.53,.374)));
          vec2 uv=clamp(art*vec2(1.031,1.524)+.5,.01,.99);
          uv.x=(uv.x+mod(seed+step(hit.x,2.8),3.))/3.;
          room=mix(room,texture2D(pictures,uv).rgb*.53,rect(art,vec2(.485,.328)));
          if(q.y<1.125)room=vec3(.036,.018,.009)*(.78+.25*step(.09,fract(tile.x*3.)));
          if(abs(q.y-1.12)<.036)room=vec3(.211,.094,.046);
        }
        // A brass pendant hangs in front of the rear wall.
        if(wall>1.13 && (lobby || sin(seed*4.)>.03)){
          vec2 light=st+slope*1.13-vec2(.35*cos(seed*4.5),ceiling-.91-.174*sin(seed*3.4));
          if(abs(light.x)<.009&&light.y>0.)room*=.16;
          if(abs(light.x)<.14-.31*light.y&&abs(light.y-.07)<.082)room=vec3(.44,.228,.058);
          float d=length(light);
          room+=vec3(1.,.559,.182)*(2.*(1.-smoothstep(.076,.084,d))+.397*exp(-4.6*d));
        }
        // Pleats and tiebacks lie just inside the window. The café entrance
        // has no curtains and the first floor is partly drawn.
        vec2 cloth=(st+slope*.135)/vec2(r,h);
        float u=abs(cloth.x);
        float opening=.66+.18*cos(seed*3.)-1.05*pow(abs(cloth.y-.41),1.52);
        if(seed==1.)opening=1.4;
        if(lobby)opening+=.31;
        float pleat=(u-opening)*31.+seed;
        float folds=.56+.18*sin(pleat)+.098*sin(2.*pleat+.4)+.053*sin(6.*pleat);
        vec3 linen=mix(vec3(.67,.55,.396),vec3(.666,.715,.724),.5+.47*cos(seed*2.));
        room=mix(room,linen*folds*(1.-.48*cloth.y),smoothstep(opening-.016,opening+.012,u));
        float angle=clamp(-view.y+.155*view.x,0.,1.);
        vec3 sky=mix(vec3(.075,.126,.154),vec3(.259,.477,.661),smoothstep(.091,.63,angle));
        float rim=.115+.55*pow(1.-view.z,3.);
        room=mix(room,sky,rim);
        float edge=min(r-length(vec2(st.x,max(0.,st.y-h+r))),st.y);
        room*=.69+.31*smoothstep(0.,.137,edge);
        gl_FragColor=vec4(room,1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`
  });
  mat.addEventListener("dispose",()=>pictures.dispose());
  const mesh=new T.Mesh(mergeGeometries(openings),mat);
  mesh.name="Arched lights";
  return mesh;
}
