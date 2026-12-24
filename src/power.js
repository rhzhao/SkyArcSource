// The original simulator already models two independent, rate-limited
// stages. Map the new scale into that single command, never add velocity.
export const throttleLimit=1.2
export function pilotCommand(lever){
  if(lever<=.6)return Math.max(0,lever)
  if(lever<=1){
    const t=(lever-.6)*2.5
    return .6+.2*t*(2-t)
  }
  return Math.min(1,.805+.195*(lever-1)*5)
}
// Inverse of the display lever curve. The A/T reports a native command,
// not engine spool. Hand off from that command on manual disengagement.
export function leverPosition(pla){
  if(pla<=.6)return Math.max(0,pla)
  if(pla>=.8-1e-7&&pla<=.805)return 1
  if(pla<.8)return 1-.4*Math.sqrt((.8-pla)/.2)
  return 1+.2*Math.min(1,(pla-.805)/.195)
}
// Provide a short notch at 100% in either direction. Releasing a key at
// that notch holds dry power, and a second press passes it immediately.
export function moveThrottle(f,rate,h){
  if(!rate){f.notch=0;return}
  if(f.notch>0&&f.throttle===1&&Math.sign(rate)===f.notchDir){
    f.notch=Math.max(0,f.notch-h)
    return
  }
  const next=Math.max(0,Math.min(throttleLimit,f.throttle+rate*h))
  if((f.throttle<1&&next>=1)||(f.throttle>1&&next<=1)){
    f.throttle=1;f.notch=.18;f.notchDir=Math.sign(rate)
  }else{f.throttle=next;f.notch=0}
}
export function sliderCommand(fraction){
  const n=Math.round(Math.max(0,Math.min(1,fraction))*120)
  return Math.abs(n-100)<=2?1:n/100
}
