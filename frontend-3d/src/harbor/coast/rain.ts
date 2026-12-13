import * as T from "three";

// A second rendering of the town for wet stones would double the cost of
// reflections. Reproject the harbour pass and fade it at the frustum edges.
export function rainMirror(){
  return {
    started:false,
    target:null as T.WebGLRenderTarget|null,
    lagoon:{value:null as T.Texture|null},
    lagoonVP:{value:new T.Matrix4()},
    reflecting:{value:0}
  };
}

export type RainMirror=ReturnType<typeof rainMirror>;

export function wetLimestone(shader:Parameters<T.Material["onBeforeCompile"]>[0], mirror:RainMirror) {
  const {lagoon,lagoonVP,reflecting}=mirror;
  Object.assign(shader.uniforms,{lagoon,lagoonVP,reflecting});
  shader.vertexShader="varying vec3 vQuay;\n"+shader.vertexShader.replace("#include <begin_vertex>",`
    #include <begin_vertex>
    vQuay=(modelMatrix*vec4(transformed,1.)).xyz;
  `);
  shader.fragmentShader=`
    uniform mat4 lagoonVP;
    uniform sampler2D lagoon;
    uniform float reflecting;
    varying vec3 vQuay;
    // Continuous value noise in metres, stable during camera movement.
    float pebble(vec2 p){
      vec3 p3=fract(p.xyx*vec3(.1031,.103,.0973));
      p3+=dot(p3,p3.yzx+33.33);
      return fract((p3.x+p3.y)*p3.z);
    }
    float patchy(vec2 p){
      vec2 k=floor(p),u=fract(p);
      u=u*u*(3.-2.*u);
      return mix(mix(pebble(k),pebble(k+vec2(1,0)),u.x),
        mix(pebble(k+vec2(0,1)),pebble(k+1.),u.x),u.y);
    }
  `+shader.fragmentShader.replace("#include <roughnessmap_fragment>",`
    #include <roughnessmap_fragment>
    vec2 m=vQuay.xz*vec2(.28,.53);
    float puddle=.67*patchy(m)+.22*patchy(m*3.3)+.11*patchy(m*10.7);
    puddle+=.13*(1.-zone.g)+.15*max(0.,.33-rock.r);
    float damp=smoothstep(.37,.67,puddle)*paved;
    float pool=smoothstep(.69,.762,puddle)*paved;
    diffuseColor.rgb*=mix(vec3(1.),vec3(.46,.51,.56),damp);
    roughnessFactor=mix(roughnessFactor,.43,damp);
    roughnessFactor=mix(roughnessFactor,.265,pool);
  `).replace("normal=normalize(tbn*nm);",`
    nm.xy*=1.-.81*pool;
    normal=normalize(tbn*nm);
  `).replace("#include <opaque_fragment>",`
    if(damp>.05 && reflecting<.5){
      vec3 ray=cameraPosition-vQuay;
      float distanceToEye=length(ray);
      vec4 projected=lagoonVP*vec4(vQuay.x,-.32,vQuay.z,1.);
      vec2 uv=.5+.5*projected.xy/max(projected.w,.001);
      uv+=nm.xy*vec2(.039,.122)+.002*vec2(warm,grass.r);
      vec2 edge=min(uv,1.-uv);
      float mask=smoothstep(.005,.075,min(edge.x,edge.y))*(1.-smoothstep(26.,46.,distanceToEye));
      vec3 glint=texture2D(lagoon,clamp(uv,.002,.998)).rgb;
      float f=.08+.71*pow(1.-clamp(ray.y/distanceToEye,0.,1.),3.);
      outgoingLight=mix(outgoingLight,min(glint,vec3(1.68)),mask*f*(.14*damp+.68*pool));
    }
    #include <opaque_fragment>
  `);
}
