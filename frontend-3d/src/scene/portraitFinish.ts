import * as T from "three";

// Centre, radii and front depth measured in each supplied mesh's bind pose,
// in fractions of body height. A depth gate keeps the catchlight off the fringe.
type Face = [number,number,number,number,number,number,number];
const eyes:Record<string,Face>={
  stelle:[-.04025,.81815,.04420,.81890,.0149,.0175,.0926],
  player:[-0.0525, 0.753125, 0.04875, 0.753125, 0.01625, 0.01875, 0.113],
  pompom:[-0.068125, 0.54375, 0.069375, 0.54375, 0.025625, 0.03375, 0.142],
  hutao:[-0.055, 0.70875, 0.053125, 0.70875, 0.02125, 0.02, 0.146],
  zhongli:[-0.04, 0.790625, 0.041875, 0.790625, 0.01125, 0.010625, 0.096],
  herta:[-0.03125, 0.753125, 0.030625, 0.753125, 0.009375, 0.009375, 0.056],
  nicole:[-0.04125, 0.7825, 0.03875, 0.78375, 0.013125, 0.01125, 0.094],
  bangboo:[-0.08375, 0.57, 0.0825, 0.57, 0.026875, 0.026875, 0.178],
  aventurine:[-0.046875, 0.76, 0.051875, 0.76, 0.014375, 0.011875, 0.116],
};

// Lip contours follow the supplied expressions, including the slight frowns.
// The two mascots have a different muzzle / display and retain their own art.
const lips:Record<string,number[]>={
  stelle:[-.00355,.77205,.1157,.0084,.00205],
  player:[-.001875,.70375,.11923,.0076,-.0014],
  zhongli:[.000625,.7475,.11409,.0092,-.0017],
  herta:[-.000625,.7175,.07332,.0069,.00045],
  hutao:[-.001875,.660625,.17044,.0136,.0037],
  nicole:[-.000625,.7425,.11126,.0144,.00155],
  aventurine:[.000625,.70125,.12816,.0144,.0018],
};

export function finishPortrait(mat:T.MeshStandardMaterial,regular:T.MeshStandardMaterial,id:string,height:number){
  const [lx,ly,rx,ry,w,h,z]=eyes[id];
  const breeze=new T.Vector4((lx+rx+ly)*34,0,
    id==="bangboo"||id==="pompom"?0:1,id==="stelle"?2:id==="player"?1:0);
  mat.vertexColors=true;
  mat.normalScale.setScalar(.78);
  mat.envMapIntensity=1.25;
  mat.customProgramCacheKey=()=>"harbor-portrait-v4-"+regular.customProgramCacheKey();
  mat.onBeforeCompile=(shader,renderer)=>{
    // Retain the harbor chair/bench contact correction when detail changes.
    regular.onBeforeCompile(shader,renderer);
    const [mx,my,mz,mw,tilt]=lips[id]??[0,0,2,1,0];
    shader.uniforms.uLip={value:new T.Vector4(mx,my,mz,mw)};
    shader.uniforms.uCurve={value:tilt};
    shader.uniforms.uBreeze={value:breeze};
    shader.uniforms.uInvHeight={value:1/height};
    shader.uniforms.uEyes={value:new T.Vector4(lx,ly,rx,ry)};
    shader.uniforms.uIris={value:new T.Vector4(w,h,z,id==="bangboo"||id==="pompom"?0:1)};
    shader.vertexShader="varying vec3 vBind; uniform float uInvHeight; uniform vec4 uBreeze;\n"+
      shader.vertexShader.replace("#include <begin_vertex>",`
        #include <begin_vertex>
        vBind=position*uInvHeight;
        float t=uBreeze.x;
        float stride=uBreeze.y;
        // Bind-space masks give both sides of a UV seam exactly the same
        // displacement. Leave skin, the ankles, hands and all rigid pins alone.
        float locks=smoothstep(.58,.712,vBind.y)*(1.-smoothstep(.72,.905,vBind.y))
                 *max(smoothstep(.065,.13,abs(vBind.x)),1.-smoothstep(-.098,-.032,vBind.z));
        float wave=sin(2.17*t+vBind.x*31.+vBind.z*8.)+.47*sin(4.17*t+vBind.y*35.);
        if(uBreeze.w>1.5){
          // Her long side locks end below the shoulders. Keep the face, pin
          // and the jacket rigid and let only the free tips catch the wind.
          float back=1.-smoothstep(-.078,-.016,vBind.z);
          float side=smoothstep(.054,.105,abs(vBind.x));
          locks=smoothstep(.586,.648,vBind.y)*(1.-smoothstep(.71,.802,vBind.y))
            *max(back,side*(1.-smoothstep(.131,.165,abs(vBind.x))));
          transformed.z-=locks*(.0019+.004*stride)*cos(t*2.91+vBind.x*24.)/uInvHeight;
          float sash=1.-smoothstep(.009,.015,abs(vBind.x-.544*(vBind.y-.491)));
          sash*=1.-smoothstep(-.096,-.055,vBind.z);
          float free=sash*(1.-smoothstep(.348,.534,vBind.y));
          transformed.x+=free*wave*(.002+.007*stride)/uInvHeight;
          transformed.z-=free*(.004*wave+.012*stride)/uInvHeight;
        }
        transformed.x+=uBreeze.z*locks*wave*(.00172+stride*.0026)/uInvHeight;
        #ifdef USE_COLOR_ALPHA
          if(uBreeze.w>.5 && color.a<.93 && uv.x>.45){
            float h=uv.y;
            float side=sign(vBind.x);
            float flutter=sin(3.46*t-5.2*h+side*.47)+.44*sin(6.31*t-6.7*h);
            float lag=h*h*(.62+.38*h);
            transformed.x+=lag*(.010+stride*.018)*flutter/uInvHeight;
            transformed.z-=lag*(.008+.038*stride+.007*sin(3.4*t+side-5.*h))/uInvHeight;
            transformed.y+=lag*(.021*stride+.004*flutter)/uInvHeight;
          }
        #endif
      `);
    shader.fragmentShader=`
      varying vec3 vBind;
      uniform vec4 uEyes, uIris, uLip, uBreeze;
      uniform float uCurve;
      float bell(vec2 p){ return exp(-dot(p,p)); }
    `+shader.fragmentShader
      .replace("#include <color_fragment>",`#include <color_fragment>
        float fitting=0., alloy=0.;
        #ifdef USE_COLOR_ALPHA
          if(vColor.a<.94){
            fitting=1.;
            alloy=vColor.a;
            diffuseColor=vec4(vColor.rgb,1.);
          }
        #endif
        vec2 origin=vBind.x<0.?uEyes.xy:uEyes.zw;
        vec2 pupil=(vBind.xy-origin)/uIris.xy;
        float faceZ=1.-smoothstep(.007,.018,abs(vBind.z-uIris.z));
        float iris=faceZ*(1.-smoothstep(.62,1.,length(pupil)));
        vec2 cheek=vec2(abs(pupil.x-0.4*sign(origin.x)),pupil.y+1.3);
        float blush=faceZ*uIris.w*bell(cheek*vec2(.66,1.65));
        if(uBreeze.w>1.5){
          // Painted amber iris and pearl-grey locks. The rear strap has
          // two gold selvedges and a copper chevron woven along the bias.
          float band=abs(vBind.x-.544*(vBind.y-.491));
          float ribbon=(1.-smoothstep(.008,.0105,band))*(1.-smoothstep(-.047,-.028,vBind.z))
            *smoothstep(.347,.36,vBind.y)*(1.-smoothstep(.585,.60,vBind.y));
          float twill=abs(fract((vBind.y+band*.57)*47.)-.5);
          float thread=1.-smoothstep(.06,.16,twill);
          float seam=smoothstep(.0055,.0067,band);
          float aaTwill=1.-smoothstep(.002,.006,fwidth(vBind.y));
          diffuseColor.rgb*=mix(vec3(1.),vec3(.96,.63,.31),ribbon*(.33+.31*thread*aaTwill+.36*seam));
          diffuseColor.rgb*=mix(vec3(1.),vec3(1.05,.91,.73),iris);
          blush*=1.55;
        }
        diffuseColor.rgb*=mix(vec3(1.),vec3(1.,.79,.78),blush);
        diffuseColor.rgb*=1.+iris*(.105-.34*smoothstep(.0,.8,pupil.y));
      `)
      .replace("#include <metalnessmap_fragment>",`#include <metalnessmap_fragment>
        float metal=smoothstep(.2,.87,metalnessFactor);
        roughnessFactor=clamp(roughnessFactor*.81+.04-.10*metal,.27,.9);
        metalnessFactor=mix(min(.86,metalnessFactor),alloy,fitting);
        roughnessFactor=mix(roughnessFactor,.215,max(fitting,iris));
      `)
      .replace("#include <normal_fragment_maps>",`
        vec3 surfaceNormal=normal;
        #include <normal_fragment_maps>
        normal=mix(normal,surfaceNormal,fitting);
      `)
      .replace("#include <opaque_fragment>",`
        vec3 eyeDir=normalize(vViewPosition);
        vec3 reflected=reflect(-eyeDir,normal);
        float edge=pow(1.-clamp(dot(normal,eyeDir),0.,1.),3.);
        vec3 albedo=diffuseColor.rgb;
        vec3 bounce=(.064*albedo+.021*sqrt(albedo))*vec3(1.0,.93,.87);
        outgoingLight+=bounce+edge*(.035+.19*sqrt(albedo))*vec3(.77,.86,1.);

        // An anti-aliased woven sheen in shadow, with a separate broad light
        // band running across the locks above the face.
        float cloth=(1.-smoothstep(.54,.68,vBind.y))*(1.-metal)*(1.-fitting);
        vec2 weave=(vBind.xy+vec2(.35,.51)*vBind.z)*1300.;
        float grain=sin(weave.x)*sin(weave.y)*(1.-smoothstep(1.,3.,length(fwidth(weave))));
        outgoingLight+=cloth*(.008+.011*edge)*vec3(.67,.77,1.);
        outgoingLight*=1.+cloth*grain*.045;
        float lock=max(smoothstep(.012,.054,vBind.y-origin.y),1.-smoothstep(-.01,.05,vBind.z));
        float hair=lock*smoothstep(.55,.73,vBind.y)*(1.-fitting)*(1.-metal)*uIris.w;
        float angle=atan(vBind.x,vBind.z+.00001)+.42*vBind.y;
        float fiber=angle*154.;
        float comb=sin(fiber)*(1.-smoothstep(1.,3.,fwidth(fiber)));
        float sheen=exp(-pow(abs(normal.y-.28+.018*comb)*5.,2.));
        outgoingLight+=hair*(.012+.125*sheen)*(.18+sqrt(albedo))*vec3(.78,.86,1.);

        if(uBreeze.w>1.5){
          float ash=hair*(1.-smoothstep(.045,.12,abs(albedo.b-albedo.r)));
          float stroke=sin(97.*angle+2.1*sin(8.*angle+vBind.y*7.));
          float strand=stroke*(1.-smoothstep(.5,2.5,fwidth(angle)*97.));
          outgoingLight*=mix(vec3(1.),vec3(.87,.91,1.04)*(1.+.046*strand+.026*comb),ash);
          outgoingLight+=vec3(.044,.028,.008)*iris*bell((pupil+vec2(0.,.58))*vec2(1.4,5.));
        }
        vec2 sparkle=pupil+(uBreeze.w>1.5?vec2(.49,-.43):vec2(.33,-.32))-.22*reflected.xy;
        float glint=bell(sparkle*vec2(6.,8.))+.52*bell((sparkle-vec2(.63,-.67))*10.);
        outgoingLight+=iris*(glint*vec3(1.35,1.44,1.57)+.08*bell((pupil+vec2(.0,.58))*vec2(1.7,5.)));
        float dx=(vBind.x-uLip.x)/uLip.w;
        float lipY=vBind.y-uLip.y-uCurve*min(dx*dx,1.);
        float aa=max(.00042,.52*fwidth(lipY));
        float width=.0011*(1.-smoothstep(.45,1.12,abs(dx)));
        float lip=1.-smoothstep(max(0.,width-aa),width+aa,abs(lipY));
        lip*=min(1.,width/aa)*(1.-smoothstep(.004,.011,abs(vBind.z-uLip.z)));
        outgoingLight=mix(outgoingLight,vec3(.24,.068,.06),lip*.83);
        // Bright upper sky and warm horizon reflected by brass and glass.
        float strip=exp(-pow(abs(reflected.y-.44)*7.,2.));
        outgoingLight+=fitting*((.32+strip*1.22)*albedo+.036+strip*.22+edge*.16);
        #include <opaque_fragment>
      `);
  };
  return (dt:number,pace:number)=>{
    breeze.x+=Math.min(.08,dt)*(1+.5*breeze.y);
    breeze.y=T.MathUtils.damp(breeze.y,pace,6.5,dt);
  };
}
