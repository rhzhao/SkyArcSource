// Short-lived visual condensation, in simulation time. Mach only gates the
// effect. The crest is spent once per pass through a humid air mass.
// These are staging values for the fictional SA-07, not physical constants.
const smooth=(lo,hi,x)=>{
  const t=Math.min(1,Math.max(0,(x-lo)/(hi-lo)))
  return t*t*(3-2*t)
}
export class MistPulse{
  constructor(){this.reset()}
  reset(){
    this.last=-1
    this.lastMach=this.humidity=0
    this.bankExit=-Infinity
    this.ready=true
    this.wetEntry=false
    this.started=-Infinity
    this.age=this.strength=this.shed=this.breakup=this.phase=0
    this.sequence=0
  }
  update(f,flow){
    const t=f.time,m=f.mach
    if(t<this.last||t-this.last>.35||f.ground)this.reset()
    if(this.last===t)return
    const dt=this.last<0?0:t-this.last
    const before=this.lastMach
    const rising=m>=before
    const threshold=rising?.989:1.009
    const crossed=dt>0&&(rising?before<threshold&&m>=threshold:before>threshold&&m<=threshold)
    // A broad deadband prevents the same cloud coming back when a player
    // trims the throttle or oscillates near 1.00. A distinct cloud bank
    // can still seed a second brief event at constant speed.
    if(m<.955||m>1.044)this.ready=true
    if(flow.moisture<.38)this.wetEntry=true
    if(flow.moisture<.91&&this.humidity>=.91)this.bankExit=t
    const wetArrival=flow.moisture>=.91&&this.humidity<.91&&(this.wetEntry||t-this.bankExit>.65)
    const intro=dt===0&&Math.abs(m-1)<.010
    const event=this.ready&&(crossed||intro)||wetArrival&&Math.abs(m-1)<.017
    if(event&&flow.cone>.15&&t-this.started>1.7&&!f.ground){
      const interp=crossed?dt*Math.min(1,Math.abs((m-threshold)/(m-before))):0
      this.started=t-interp
      this.sequence++
      this.ready=false;this.wetEntry=false
      const seed=f.p.x*.00461+f.p.z*.00267+f.p.y*.00173+this.sequence*2.414
      this.phase=seed%(Math.PI*2)
      // Swifter crossings pull the leading lip through the wing earlier.
      this.duration=1.28+.22*(flow.moisture-.79)+.075*Math.sin(seed)
        -.33*smooth(.03,.11,dt?Math.abs(m-before)/dt:0)
    }
    this.last=t;this.lastMach=m;this.humidity=flow.moisture
    this.age=this.sequence?(t-this.started)/this.duration:0
    const a=this.age,tail=smooth(.39,.98,a)
    this.breakup=tail
    this.strength=flow.cone*smooth(.015,.252,a)*(1-tail)
    this.shed=flow.cone*smooth(.21,.59,a)*(1-smooth(.65,1.07,a))
    if(wetArrival)this.wetEntry=false
  }
}
