# Emulates the M2 chain with numpy float16 (per-op RTNE rounding) vs FP32 reference.
# NOT a GPU measurement: Metal may fuse/keep half ops in wider precision; no tonemap of the real post.metal.
import numpy as np, json
rng=np.random.default_rng(217); N=2_000_000
f32=np.float32; h=np.float16
def run(tint,env,expo,fres,tw,spec,occ,t,framed,sunw):
  faceW=f32(0.15)+f32(0.18)*(1-np.clip((tint[:,0]-0.049)/0.035,0,1))
  w=faceW+(f32(0.965)-faceW)*fres; k=0.5+0.71*expo; r=1-tw*(0.43-0.52*np.clip(expo/0.46,0,1))
  # fp32 reference
  back=tint*(0.28+0.23*sunw)[:,None]+np.array([.009,.016,.021],f32)
  g32=(back*k[:,None])*(1-w)[:,None]+(env*r[:,None])*w[:,None]+spec
  ref=np.where(framed[:,None], g32+np.array([.63,.34,.14],f32)*(occ*(1-fres))[:,None], g32+(np.array([.024,.036,.051],f32)-g32)*t[:,None])
  # fp16 chain
  bh=(tint.astype(h)*(0.28+0.23*sunw).astype(h)[:,None]).astype(h)+np.array([.009,.016,.021],h)
  a=(bh*k.astype(h)[:,None]).astype(h); b=(np.clip(env,-32768,32768).astype(h)*r.astype(h)[:,None]).astype(h)
  base=(a+(b-a)*w.astype(h)[:,None]).astype(h)
  g16=base.astype(f32)+spec
  m=np.clip(g16,-65504,65504).astype(h)
  out=np.where(framed[:,None], g16+(np.array([.63,.34,.14],h)*(occ*(1-fres)).astype(h)[:,None]).astype(f32),
               g16+((np.array([.024,.036,.051],h)-m)*t.astype(h)[:,None]).astype(f32))
  return ref.astype(np.float64),out.astype(np.float64)
def srgb8(x):
  x=x/(1+x); x=np.where(x<=0.0031308,12.92*x,1.055*np.power(np.maximum(x,0),1/2.4)-0.055); return np.round(np.clip(x,0,1)*255)
lu=lambda lo,hi,n:np.exp(rng.uniform(np.log(lo),np.log(hi),n)).astype(f32)
cases={}
def case(name,env,spec=None,tint=None):
  tint=rng.uniform(0,0.2,(N,3)).astype(f32) if tint is None else tint
  spec=(rng.uniform(0,1,N)**8*20).astype(f32)[:,None]*np.ones(3,f32) if spec is None else spec
  ref,out=run(tint,env,rng.uniform(0,1,N).astype(f32),rng.uniform(.055,1,N).astype(f32),rng.uniform(0,1,N).astype(f32),spec,
              rng.uniform(0,1,N).astype(f32),rng.uniform(0,.67,N).astype(f32),rng.uniform(0,1,N)<.3,rng.uniform(0,1,N).astype(f32))
  ae=np.abs(out-ref); re_=ae/np.maximum(np.abs(ref),1e-12)
  d={'max_abs':float(ae.max()),'max_rel':float(re_.max()),'p99_rel':float(np.quantile(re_,.99)),'nan_or_inf':int((~np.isfinite(out)).sum())}
  for e in (1,8,64):
    c=np.abs(srgb8(out*e)-srgb8(ref*e)); d[f'8bit_codes_exposure{e}']={'max':int(c.max()),'frac_ne':float((c>0).mean())}
  cases[name]=d
case('day_env_0.01-50',lu(.01,50,(N,3)))
case('dusk_env_1e-3-1',lu(1e-3,1,(N,3)))
case('night_env_1e-6-1e-3',lu(1e-6,1e-3,(N,3)),spec=np.zeros((N,3),f32),tint=lu(1e-5,0.2,(N,3)))
case('hdr_env_1e3-1e6',lu(1e3,1e6,(N,3)))
print(json.dumps(cases,indent=1))
json.dump(cases,open(__file__.replace('numsim.py','out/numsim.json'),'w'),indent=1)
