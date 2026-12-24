import * as T from 'three'

// Periodic wind-wave spectrum. Synthesize once at world startup. Conjugate
// pairs are implicit because only the real channel of the transform is used.
export function waveTile(size=512){
  if(!Number.isInteger(size)||size<32||size>1024||(size&(size-1)))throw RangeError('FFT size')
  const n=size*size,re=new Float32Array(n),im=new Float32Array(n)
  let seed=332419
  const random=()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
  const tau=2*Math.PI
  const cs=new Float32Array(size),sn=new Float32Array(size)
  for(let i=0;i<size;i++){
    cs[i]=Math.cos(tau*i/size);sn[i]=Math.sin(tau*i/size)
  }
  // Bias towards the wind, leave oblique spectral energy to split crests.
  for(let i=0;i<n;i++){
    const x=(i%size)-size*(i%size>size/2),z=Math.floor(i/size)-size*(Math.floor(i/size)>size/2)
    const k2=x*x+z*z
    if(!k2)continue
    const envelope=Math.exp(-22/k2-18*k2/n)*(.1+.9*x*x/k2)/k2
    const phase=random()*tau,r=envelope*Math.sqrt(-2*Math.log(1-random()))
    re[i]=r*Math.cos(phase);im[i]=r*Math.sin(phase)
  }
  function transform(start,step){
    for(let a=1,b=0;a<size;a++){
      let bit=size>>1
      for(;b&bit;bit>>=1)b^=bit
      b^=bit
      if(a>=b)continue
      const A=start+a*step,B=start+b*step,u=re[A],v=im[A]
      re[A]=re[B];im[A]=im[B];re[B]=u;im[B]=v
    }
    for(let h=1;h<size;h*=2){
      const jump=size/(2*h)
      for(let base=0;base<size;base+=h*2)for(let j=0;j<h;j++){
        const u=start+(base+j)*step,v=u+h*step,a=cs[j*jump],b=sn[j*jump]
        const rx=a*re[v]-b*im[v],ry=b*re[v]+a*im[v]
        re[v]=re[u]-rx;im[v]=im[u]-ry;re[u]+=rx;im[u]+=ry
      }
    }
  }
  // Finish every row before reading a column. Interleaving the axes
  // leaves some rows untransformed and creates bright triangular streaks.
  for(let j=0;j<size;j++)transform(j*size,1)
  for(let j=0;j<size;j++)transform(j,size)
  const tile=new Uint8Array(n*4)
  let power=0,gradient=0
  for(let i=0;i<n;i++){
    power+=re[i]**2
    gradient+=(re[i]-re[i%size===0?i+size-1:i-1])**2
  }
  const scale=Math.sqrt(n/power),gain=Math.sqrt(n/gradient)
  const pack=x=>Math.round(127.5+Math.max(-127.5,Math.min(127.5,40*x)))
  for(let i=0;i<n;i++){
    const x=i%size,l=re[x===0?i+size-1:i-1],r=re[x===size-1?i-size+1:i+1]
    const u=re[(i+n-size)%n],v=re[(i+size)%n],h=re[i]
    tile[4*i]=pack((r-l)*gain*.5)
    tile[4*i+1]=pack((v-u)*gain*.5)
    tile[4*i+2]=pack((4*h-l-r-u-v)*gain)
    tile[4*i+3]=pack(h*scale)
  }
  return tile
}
export function windTexture(){
  const t=new T.DataTexture(waveTile(),512,512,T.RGBAFormat)
  t.wrapS=t.wrapT=T.RepeatWrapping
  t.magFilter=T.LinearFilter;t.minFilter=T.LinearMipmapLinearFilter
  t.generateMipmaps=true;t.anisotropy=4;t.needsUpdate=true
  return t
}
