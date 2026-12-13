import { useEffect } from "react";
import { useThree } from "@react-three/fiber";
import { RGBELoader } from "three/examples/jsm/loaders/RGBELoader.js";
import * as T from "three";
import { ASSETS } from "./coast/shared";

const panorama=ASSETS+"kloofendal_48d_partly_cloudy_puresky_2k.hdr";
const fetchSky=()=>new RGBELoader().loadAsync(panorama).catch(()=>null);
let first:ReturnType<typeof fetchSky>|undefined;
export function prepareSky(){ first??=fetchSky() }

// Resolve the environment before the town's first material compilation.
// A missing optional panorama still leaves a playable daylight scene.
export function Sky() {
  const scene=useThree(s=>s.scene);
  useEffect(()=>{
    let active=true,sky:T.Texture|null=null;
    const pending=first??fetchSky();
    first=undefined;
    scene.background=new T.Color("#b8d9ed");
    void pending.then(image=>{
      if(!active){image?.dispose();return}
      if(image){
        sky=image;
        image.mapping=T.EquirectangularReflectionMapping;
        scene.environment=scene.background=image;
        scene.backgroundRotation.y=scene.environmentRotation.y=-.43;
        scene.backgroundIntensity=1.06;
        scene.environmentIntensity=.325;
      }
      scene.userData.skyReady=true;
    });
    return ()=>{
      active=false;
      scene.background=scene.environment=null;
      delete scene.userData.skyReady;
      sky?.dispose();
    };
  },[scene]);
  return null;
}
