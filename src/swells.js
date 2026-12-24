// Wave amplitudes in metres, horizontal wave vectors in radians/metre and
// phase at t=0. Neighbouring frequencies travel in packets. Longer swells
// overtake the wind chop and interrupt the otherwise parallel crest fronts.
function spectrum(rows){
  return rows.map(([a,kx,kz,p])=>{
    const k=Math.hypot(kx,kz)
    return {a,kx,kz,k,p,w:Math.sqrt(9.81*k)}
  })
}
const ocean=spectrum([
  [.382,.070,.032,0], [.222,.098,.027,1.36],
  [.153,.137,-.024,3.41], [.091,.178,.115,5.235],
  [.041,-.066,.132,4.68], [.037,.240,.042,1.1],
  [.026,.169,-.133,2.65], [.018,.045,.203,3.92]
])
const lake=spectrum([
  [.106,.198,-.144,3.24], [.069,.276,-.118,1.36],
  [.043,.236,-.279,4.91], [.026,.406,.082,.77]
])

// A weak second harmonic sharpens only the top of each wave. Subtract its
// mean and bound the sum, preserving the calm water level used by physics.
const shape=.22,scale=1/(1+shape*.5)
function sample(bands,x,z,t,slope){
  let y=0,gx=0,gz=0
  for(const {a,kx,kz,p,w} of bands){
    const phase=kx*x+kz*z-w*t+p
    const s=Math.sin(phase)
    y+=a*(s+shape*(s*s-.5))
    if(slope){
      const d=a*Math.cos(phase)*(1+2*shape*s)
      gx+=d*kx;gz+=d*kz
    }
  }
  if(slope){slope.x=gx*scale;slope.z=gz*scale}
  return scale*y
}
// Refract neighbouring wave fronts independently of the camera. The two
// slow cross seas shear crests, leaving no globally straight wave stripes.
// Include the Jacobian in the slope so glints track the displaced geometry.
export function swellHeight(x,z,t,slope){
  const u=.009*x-.018*z+.114*t,v=.029*x+.013*z-.193*t
  const y=sample(ocean,x+7.2*Math.sin(u)+2.3*Math.cos(v),z+4.8*Math.sin(v)-5.3*Math.cos(u),t,slope)
  if(slope){
    const a=7.2*slope.x*Math.cos(u)+5.3*slope.z*Math.sin(u)
    const b=4.8*slope.z*Math.cos(v)-2.3*slope.x*Math.sin(v)
    slope.x+=.009*a+.029*b;slope.z+=-.018*a+.013*b
  }
  return y
}
export const lakeHeight=(x,z,t,slope)=>sample(lake,x,z,t,slope)

// Mesh fade is independent of the shading LOD. Buoys, wake meshes and hull
// samples must use this same near/far range, including at camera cuts.
export const seaScale=2.49
const start=690,end=1008
export function swellWeight(distance){
  const t=Math.max(0,Math.min(1,(distance-start)/(end-start)))
  return seaScale*(1-t*t*(3-2*t))
}

// The fragment stage filters the main wave and its shorter harmonic
// separately. The vertex stage takes only .x with a zero filter width.
// Each vec4 evaluates four spectral components from the shared CPU table.
function waveShader(name,bands){
  let body=''
  for(let index=0;index<bands.length;index+=4){
    const group=bands.slice(index,index+4)
    const vec=key=>'vec4('+group.map(b=>b[key].toFixed(9)).join(',')+')'
    body+=`  {
    const vec4 kx=${vec('kx')}, kz=${vec('kz')};
    vec4 phase=q.x*kx+q.y*kz-t*${vec('w')}+${vec('p')};
    vec4 width=footprint*${vec('k')};
    vec4 a=${vec('a')}*(1.-smoothstep(vec4(1.),vec4(2.95),width));
    vec4 b=${shape}*(1.-smoothstep(vec4(.5),vec4(1.47),width));
    vec4 s=sin(phase),d=a*cos(phase)*(1.+2.*b*s);
    field+=vec3(dot(a,s+b*(s*s-.5)),dot(kx,d),dot(kz,d));
  }
`
  }
  return `vec3 ${name}Field(vec2 q,float t,float footprint){
  vec3 field=vec3(0.);
${body}  return field*${scale.toFixed(9)};
}
float ${name}Height(vec2 q,float t){return ${name}Field(q,t,0.).x;}
`
}
export const swellGLSL=waveShader('carrier',ocean)+`
const float seaScale=${seaScale};
vec3 seaField(vec2 q,float t,float footprint){
  float u=dot(q,vec2(.009,-.018))+.114*t,v=dot(q,vec2(.029,.013))-.193*t;
  vec3 w=carrierField(q+vec2(7.2*sin(u)+2.3*cos(v),4.8*sin(v)-5.3*cos(u)),t,footprint);
  float a=7.2*w.y*cos(u)+5.3*w.z*sin(u),b=4.8*w.z*cos(v)-2.3*w.y*sin(v);
  w.yz+=vec2(.009,-.018)*a+vec2(.029,.013)*b;
  return w;
}
float seaHeight(vec2 q,float t){return seaField(q,t,0.).x;}
float swellWeight(vec2 q){
  return seaScale*(1.-smoothstep(${start}.,${end}.,distance(q,cameraPosition.xz)));
}
`
export const lakeGLSL=waveShader('lake',lake)
