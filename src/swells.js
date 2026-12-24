// The same world-space harmonics move open water, buoys and boat wakes.
// Amplitude (m), projected wavenumber, angular frequency and initial phase.
const bands=[
  [.445,.046,.021,.713,0],
  [.265,.079,-.051,.963,1.36],
  [.169,.147,.059,1.254,3.41],
  [.091,-.085,.212,1.50,5.235]
]
export function swellHeight(x,z,time) {
  let y=0
  for(const [a,kx,kz,w,p] of bands)y+=a*Math.sin(kx*x+kz*z-w*time+p)
  return y
}
export const swellGLSL=`
float seaHeight(vec2 q,float t){
  return ${bands.map(([a,kx,kz,w,p])=>a+'*sin(dot(q,vec2('+kx+','+kz+'))-'+w+'*t+'+p.toFixed(3)+')').join('+')};
}
vec2 seaSlope(vec2 q,float t){
  return ${bands.map(([a,kx,kz,w,p])=>a+'*vec2('+kx+','+kz+')*cos(dot(q,vec2('+kx+','+kz+'))-'+w+'*t+'+p.toFixed(3)+')').join('+')};
}
`
