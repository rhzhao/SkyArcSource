import * as T from 'three'

// Build a single-channel, mip-filtered touchdown map. Wheels share a landing
// point and drift angle but leave individual tread gaps and spin-up marks.
// World dimensions are 40 m across by 640 m down the touchdown zone.
export function touchdownMap(){
  const w=512,h=1024,ink=new Uint8Array(w*h)
  let seed=81321
  const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
  for(let i=0;i<114;i++){
    const track=2.23+random()*4.3,offset=(random()+random()-1)*7.4
    const drift=(random()-.5)*2.3,width=.22+.25*random()
    const start=Math.round(475+(random()+random()-1)*373)
    const length=Math.floor(66+random()**2*451),strength=42+random()*130
    for(const side of [-1,1])for(const tire of [-1,1]){
      const x=offset+side*track+tire*width*.74
      const y=start+Math.floor(6*random())
      for(let k=0;k<length&&k<=y;k++){
        const f=k/length
        const center=(20+x+drift*f-offset*f*.24)*w/40
        const halfWidth=width*(.87+random()*.23)*w/80
        const density=strength*(1-f)**2*(.77+.23*random())*Math.min(1,k*.28)
        for(let a=Math.floor(center-halfWidth);a<=Math.ceil(center+halfWidth);a++){
          const d=Math.abs(a-center)/halfWidth
          if(d>=1)continue
          const idx=(y-k)*w+a
          const amount=density*Math.min(1,(1-d)*3.1)*(d>.26&&d<.5?.56:1)
          ink[idx]+=Math.min(255-ink[idx],amount*(1-ink[idx]/255))
        }
      }
    }
  }
  const tex=new T.DataTexture(ink,w,h,T.RedFormat)
  tex.generateMipmaps=true;tex.needsUpdate=true
  tex.magFilter=T.LinearFilter;tex.minFilter=T.LinearMipmapLinearFilter
  tex.anisotropy=4
  return tex
}
