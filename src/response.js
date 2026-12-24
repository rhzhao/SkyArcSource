// Game tuning for the SkyArc airframe. SI units. Use pressure to schedule
// stick travel and TAS to limit extra curvature at high speed. The original
// solver still models surface forces, stall, engine and actuator dynamics.
export function smooth(lo,hi,value){
  const t=Math.max(0,Math.min(1,(value-lo)/(hi-lo)))
  return t*t*(3-2*t)
}

export class PitchResponse{
  command=0
  extra=0
  update(pitch,tas,density,airborne,stabilized=true){
    this.command=pitch
    this.extra=0
    if(!pitch||!airborne)return
    const pressure=.5*density*tas*tas
    const equivalent=Math.sqrt(2*pressure/1.225)
    const low=smooth(34,187,equivalent)
    const high=smooth(264,439,equivalent)
    // Leave the native centre response at normal cruise. At the fast end,
    // spread the stick command across the range before the solver saturates.
    const sensitivity=(.19+.81*low)*(1-.66*high)
    // Match the stabilizer's own 2% hold zone. Once the hold releases,
    // compensate for its lost trim at low pressure. A slow fade from
    // zero here would briefly push the nose down with positive stick.
    // At very high speed keep a small margin above the hold threshold.
    // Otherwise changing airspeed can make a constant pull toggle trim.
    const trim=stabilized && pitch>.02 ? (.080*(1-low)+.004*high)*(1-pitch) : 0
    this.command=pitch+airborne*((sensitivity-1)*pitch+trim)
    const outer=smooth(.60-.34*high,1,Math.abs(pitch))
    if(!outer)return
    const available=smooth(63,224,equivalent)
    const curvature=1.22/Math.sqrt(1+(tas/320)**4)
    this.extra=pitch*outer*(pitch>0?.70:.64)*available*curvature
  }
}
