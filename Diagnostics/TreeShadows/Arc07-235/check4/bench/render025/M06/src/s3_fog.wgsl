fn fog(c:vec3f,p:vec3f)->vec3f{
 let ray=p-g.eye.xyz;
 let d=max(.01,length(ray));
 let rd=ray/d;
 let h0=max(0.,g.origin.y+g.eye.y);
 let h1=max(0.,g.origin.y+p.y);
 let h=(h0+h1)*.5;
 let sea=sat(g.climate.x);
 let storm=sat(g.climate.x-1.);
 // Always integrate from the lower endpoint. This keeps a nearly horizontal
 // ray and a ray entering the marine layer from above numerically stable.
 let falloff=1./(435.-sea*260.+storm*170.);
 let slope=abs(h1-h0)*falloff;
 let path=exp(-min(h0,h1)*falloff)*select((1.-exp(-slope))/max(slope,.002),1.-.5*slope,slope<.002);
 var extinction=.000051+sea*.00033+storm*.00047;
 if sea>.01 && min(h0,h1)<1080.{
   let uv=g.origin.xz+(g.eye.xz+p.xz)*.5-marine_drift();
   let bank=.71+.39*noise(uv*.00092)+.20*noise(uv*.0024);
   extinction*=mix(1.,bank,sea);
 }
 let clear=(.000032+.000012*sea+.000043*storm)*exp(-h*.00015);
 // Lift only the distant clear-air veil. Leave coastal fog and storms intact.
 let reach=1.-.26*(1.-sea)*smoothstep(1500.,9200.,d);
 // Additional haze never clears a weather bank. Contrast drops to 2% at
 // the selected range; the last third fades into the same sky as culled tiles.
 let v=g.atmosphere.x;
 let ratio=select(0.,d/max(v,1.),v>0.);
 let attenuation=max(d*(clear+path*extinction)*reach,3.912*ratio);
 // One horizon colour serves the veil, the twilight sheets and their haze.
 let hue=marine_scatter(rd);
 let transmittance=exp(-attenuation)*(1.-smoothstep(.96,1.32,ratio));
 if transmittance<.002{return twilight_veil_s(hue,rd,d,hue);}
 let eye=g.origin.xyz+g.eye.xyz;
 var shaded=c;
 if eye.x>3800. && eye.x<10300. && eye.z< -2700. && eye.z> -8500. {
   shaded=plunge_mist(c,eye,rd,d);
 }
 return twilight_veil_s(aerial_clouds(mix(hue,shaded,transmittance),p,ray),rd,d,hue);
}
