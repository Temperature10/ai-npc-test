import * as T from "three";
import { canvas, painted, random } from "./shared";

// Back wall, damask curtains and shop shelving form a single atlas. The view
// ray offsets the room behind fixed glazing, even for first-person passers-by.
export function glass(pane:T.InstancedMesh<T.PlaneGeometry,T.MeshStandardMaterial>){
  const ctx=canvas(1536,1024),rng=random(712);
  for(let i=0;i<8;i++){
    ctx.save();ctx.translate((i%4)*384,Math.floor(i/4)*512);ctx.beginPath();ctx.rect(0,0,384,512);ctx.clip();
    const shop=i>=6;
    const bg=ctx.createLinearGradient(0,0,0,512);
    bg.addColorStop(0,"#121717");bg.addColorStop(.46,["#383c37","#494337","#3e4038","#2e362f","#302821","#8a6040","#493523","#604331"][i]);bg.addColorStop(1,"#161717");
    ctx.fillStyle=bg;ctx.fillRect(0,0,384,512);
    if(shop){
      for(let j=0;j<4;j++){
        const y=204+83*j;
        ctx.fillStyle="#21130b";ctx.fillRect(0,y,384,16);
        ctx.fillStyle="#a77847";ctx.fillRect(0,y,384,4);
        for(let l=0;l<14;l++){
          const h=20+rng()*43,x=12+l*26;
          ctx.fillStyle=["#47533d","#5b2e1a","#87622f","#232d1e","#aa7a42"][Math.floor(rng()*5)];
          ctx.fillRect(x,y-h,16,h);ctx.fillRect(x+5,y-h-15,6,16);
          ctx.fillStyle="#dab470";ctx.fillRect(x+2,y-h*.6,12,h*.41);
        }
      }
      for(const x of [99,286]){
        ctx.fillStyle="#110e0a";ctx.fillRect(x,0,3,114);
        const light=ctx.createRadialGradient(x,126,3,x,126,124);
        light.addColorStop(0,"#ffc47dcb");light.addColorStop(1,"#d8953100");
        ctx.fillStyle=light;ctx.fillRect(x-124,2,248,248);
        ctx.fillStyle="#ffdf96";ctx.beginPath();ctx.arc(x,126,14,0,6.29);ctx.fill();
      }
    }else{
      for(let k=0;k<2;k++){
        ctx.save();if(k){ctx.translate(384,0);ctx.scale(-1,1)}
        const w=[137,192,105,86,150,164][i]+rng()*37;
        for(let j=0;j<w;j+=1.32){
          const y=(.5+.5*Math.sin(j*.23+.13*Math.sin(j*.67)))**1.6;
          const c=85+91*y+21*rng();
          ctx.strokeStyle="rgba("+c+","+(c*.93)+","+(c*.84)+",.77)";
          ctx.lineWidth=1.8;
          ctx.beginPath();ctx.moveTo(j,0);
          ctx.bezierCurveTo(j,130,j*(i===1?1:.36),299,j*(i===1?1:.72),525);
          ctx.stroke();
        }
        ctx.restore();
      }
      if(i===3||i===4){
        for(let y=0;y<(i===3?168:291);y+=15){
          ctx.fillStyle="#251d17";ctx.fillRect(0,y,384,15);
          ctx.fillStyle="#967451";ctx.fillRect(0,y+2,384,9);
          ctx.fillStyle="#c4ab85";ctx.fillRect(0,y+2,384,3);
        }
      }
    }
    ctx.restore();
  }
  const mat=pane.material;
  mat.map?.dispose();mat.map=painted(ctx);
  mat.roughness=.146;mat.metalness=.17;mat.envMapIntensity=1.35;
  mat.onBeforeCompile=s=>{
    s.vertexShader="attribute float showcase; varying vec3 vGlazing;\n"+s.vertexShader.replace("#include <uv_vertex>",`
      #include <uv_vertex>
      vec3 origin=instanceMatrix[3].xyz;
      vec3 dir=normalize(cameraPosition-origin);
      float variant=fract(sin(dot(floor(origin*4.),vec3(.319,1.37,2.93)))*724.11);
      vGlazing=vec3(-dot(normalize(instanceMatrix[0].xyz),dir),-dir.y,
        showcase>.5?7.:origin.y<1.79&&length(instanceMatrix[0].xyz)>1.265&&variant>.71?6.:floor(variant*6.));
    `);
    s.fragmentShader="varying vec3 vGlazing;\n"+s.fragmentShader.replace("#include <map_fragment>",`
      vec2 g=vMapUv;
      vec2 roomUV=.17+g*.66+vGlazing.xy*.152;
      vec2 cell=vec2(mod(vGlazing.z,4.),1.-floor(vGlazing.z/4.));
      vec3 room=texture2D(map,(cell+roomUV)*vec2(.25,.5)).rgb;
      if(vGlazing.z>6.5){
        float glow=exp(-length((g-vec2(.5,.746))*vec2(5.2,7.9)));
        float rib=step(.974,fract(g.x*7.));
        room=mix(vec3(.048,.024,.009),vec3(.96,.515,.127),glow)+rib*vec3(.044,.012,.005);
      }
      vec2 reveal=min(g,1.-g);
      float frame=smoothstep(.004,.083,min(reveal.x,reveal.y));
      float glare=smoothstep(.035,.81,-vGlazing.y+(g.y-.5)*.48);
      vec3 sky=mix(vec3(.019,.029,.031),vec3(.155,.23,.31),glare);
      diffuseColor.rgb*=mix(room*vec3(1.08,1.,.95),sky,.25)*(.23+.77*frame);
      diffuseColor.rgb+=sky*.31;
      // Let the objects under the lamps show through, even on the shaded quay.
      if(vGlazing.z>=6.)diffuseColor.rgb+=room*vec3(.81,.59,.37);
    `).replace("#include <opaque_fragment>",`
      if(vGlazing.z>=6.)outgoingLight+=room*vec3(.47,.28,.11);
      #include <opaque_fragment>
    `);
  };
}
