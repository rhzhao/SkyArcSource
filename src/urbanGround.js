import * as T from 'three'

// Bake setbacks once into the ground surface. No stack of transparent
// grass, driveway or plaza decals competing with the terrain's depth.
export function cityCover(){
  const width=1024,height=3328,data=new Uint8Array(width*height*2)
  const tex=new T.DataTexture(data,width,height,T.RGFormat)
  tex.generateMipmaps=true;tex.magFilter=T.LinearFilter;tex.minFilter=T.LinearMipmapLinearFilter
  tex.needsUpdate=true
  return tex
}
export function stampCity(light,plan,plots){
  const map=light.u?.uCityLand?.value
  if(!map)return
  const {width,height,data}=map.image
  data.fill(0)
  const s=4
  function stamp(x,z,a,b,c,sn,r,tone,ao){
    const size=Math.ceil((Math.hypot(a,b)+r)/s)
    const u=Math.floor(x/s),v=Math.floor(z/s)+1536
    for(let i=Math.max(0,u-size);i<=Math.min(width-1,u+size);i++)
      for(let j=Math.max(0,v-size);j<=Math.min(height-1,v+size);j++){
        const dx=s*(i+.5)-x,dz=s*(j+.5-1536)-z
        const dist=Math.hypot(Math.max(Math.abs(c*dx-sn*dz)-a,0),Math.max(Math.abs(sn*dx+c*dz)-b,0))
        if(dist>=r)continue
        const k=(i+j*width)*2
        const t=Math.min(1,(r-dist)/(.77*r))
        data[k]=Math.max(data[k],tone*t*t*(3-2*t))
        data[k+1]=Math.max(data[k+1],ao*Math.max(0,1-dist/10))
      }
  }
  for(const {path,width,rank} of plan.routes)for(let i=0;i<path.length;i+=2){
    const p=path[i]
    stamp(p.x,p.z,width*.5+2,7,p.nx,-p.nz,12,144+40*rank,76)
  }
  for(const p of plots)stamp(p.x,p.z,p.a,p.b,p.c,p.s,p.home?12:22,p.home?165:248,p.home?91:158)
  map.needsUpdate=true
}
export const urbanGround=`
uniform sampler2D uCityLand;
vec3 cityLevel(vec3 base,vec3 p,float noiseA,float noiseB){
  vec2 uv=p.xz/vec2(4096.,13312.)+vec2(0.,6144./13312.);
  vec2 land=texture2D(uCityLand,uv).rg;
  float area=smoothstep(.02,.66,land.r)*smoothstep(3.,15.,p.y);
  vec3 soil=mix(vec3(.293,.357,.202),vec3(.394,.393,.36),smoothstep(.25,.762,land.r));
  soil*=.767+.238*noiseA+.134*noiseB;
  return mix(base,soil,area)*(1.-land.g*.42);
}
`
