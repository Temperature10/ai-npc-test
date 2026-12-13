import * as T from "three";
import {Batch,random} from "./shared";

export function displays(town:T.Group) {
  const rng=random(702);
  const glass=new T.MeshStandardMaterial({transparent:true,depthWrite:false,opacity:.16,
    color:0x7393ab,roughness:.091,metalness:.67,envMapIntensity:2.6});
  glass.onBeforeCompile=s=>{
    s.fragmentShader=s.fragmentShader.replace("#include <opaque_fragment>",`
      float fresnel=pow(1.-max(dot(normal,normalize(vViewPosition)),0.),3.);
      diffuseColor.a+=.54*fresnel;
      outgoingLight+=vec3(.043,.084,.099)*fresnel;
      #include <opaque_fragment>
    `);
  };
  const pane=new Batch(new T.PlaneGeometry(),glass);
  const wood=new Batch(new T.BoxGeometry(),new T.MeshStandardMaterial({roughness:.61}));
  const bottle=new Batch(new T.LatheGeometry([[.001,0],[.45,.01],[.5,.054],[.5,.657],[.47,.744],
    [.215,.813],[.192,.966],[.24,.98],[.24,1],[.001,1]].map(([r,y])=>new T.Vector2(r,y)),9),
    new T.MeshStandardMaterial({metalness:.19,roughness:.195,envMapIntensity:1.84}));
  const pantry=new Batch(new T.SphereGeometry(.5,10,6),new T.MeshStandardMaterial({roughness:.75}));
  const brass=new Batch(new T.CylinderGeometry(.51,.51,1,12),new T.MeshStandardMaterial({roughness:.38,metalness:.16}));
  const lamp=new Batch(new T.SphereGeometry(.5,10,6),
    new T.MeshStandardMaterial({color:0xffcb86,emissive:0xffbf66,emissiveIntensity:1.46}));
  function add(p:T.Vector3,w:number,h:number,yaw:number,seed:number){
    const c=Math.cos(yaw),s=Math.sin(yaw);
    const put=(b:Batch,u:number,y:number,z:number,sx:number,sy:number,sz:number,tint:number,angle=0)=>
      b.add(p.x+c*u+s*z,p.y+y,p.z-s*u+c*z,sx,sy,sz,tint,yaw+angle);
    const type=seed%3;
    put(pane,0,0,.014,w*.954,h*.966,1,0xffffff);
    for(const x of [-.332,.332])put(wood,x*w,.4*h,.036,.016,h*.154,.028,0x835c32);
    put(wood,0,h*.32,.036,w*.946,.023,.032,0xc69958);
    put(wood,0,h*.374,-.192,.009,h*.24,.009,0x412312);
    put(brass,0,h*.288,-.192,.129,.043,.129,0xac6234);
    put(lamp,0,h*.254,-.192,.078,.099,.078,0xffdfa1);
    for(let j=0;j<2;j++){
      const y=(-.405+.32*j)*h;
      put(wood,0,y,-.192,w*.966,.046,.179,0x985532);
      put(wood,0,y+.002,-.098,w*.963,.009,.008,0xe7bd80);
      const n=type===2?9:type===1&&j===0?4:6;
      for(let i=0;i<n;i++){
        if((seed+i*7+j)%11===0)continue;
        const u=w*((i+.5)/n-.5)*.91;
        if(type===0){
          const val=.191+.135*rng();
          const tint=[0x643328,0x7f3631,0x214231,0x396739,0x957741][(i+j)%5];
          put(bottle,u,y+.025,-.185,.084,val,.084,tint);
          put(brass,u,y+.025+val*.39,-.185,.086,.075,.086,0xe5c899);
          put(brass,u,y+.025+val,-.185,.041,.031,.041,0xd1a051);
        }else if(type===1){
          const r=j===0?.098+.038*rng():.146*rng()+.20;
          const wid=j===0?.196:.113;
          const shade=[0xd49143,0xae5e25,0xe6a150,0xd07b2d][(seed+i+j)%4];
          put(pantry,u,y+.024+r*.456,-.185,wid,r,.129,shade,.186);
          for(let k=0;k<3;k++){
            const t=k-1;
            const x=u+(j===0?t*.042:0);
            const z=y+.026+r*(j===0?.648:.481+t*.206);
            wood.add(p.x+c*x-.125*s,p.y+z,p.z-s*x-.125*c,.051,.011,.012,0xf6c27e,yaw,0,j===0?.96:.371);
          }
        }else{
          const r=.116*rng()+.165;
          const tint=[0x2c7474,0xd09741,0xac5039,0x563320,0x6d946f][(i+seed*j)%5];
          put(wood,u,y+.023+r*.5,-.189,.077,r,.126,tint);
          for(const q of [.068,.082])put(wood,u,y+q,-.122,.071,.006,.01,0xffd28c);
        }
      }
    }
  }
  return {add,finish(){
    pane.finish(town,"Botteghe · glazing",false,false);
    for(const [i,batch] of [wood,bottle,pantry,brass,lamp].entries())
      batch.finish(town,"Botteghe · "+i,false,true);
  }};
}
