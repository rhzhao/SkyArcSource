// Live game instruments. Read the same post-step snapshot as the cockpit.
// The two compact buttons stay usable when the telemetry panel is closed.
import {el} from './interface.js'

export function flightPanel(f,toast){
  const panel=el('systems'),summary=el('fuelSummary'),hold=el('autoHold')
  const presets=[...panel.querySelectorAll('[data-fuel]')]
  const put=(id,value)=>{const e=el(id);if(e.textContent!==value)e.textContent=value}
  const pct=v=>Math.round(v)+'%'
  const show=open=>{
    panel.hidden=!open
    summary.setAttribute('aria-expanded',String(open))
    if(open)paint()
  }
  function fuel(index){
    f.setFuel(index)
    paint()
    toast('装油 '+Math.round(f.fuelKg)+' kg · 总重 '+(f.mass/1000).toFixed(2)+' t')
  }
  function toggle(){
    if(!f.setAuto(!f.auto)){toast(f.ground?'离地后可开启自动油门':'当前无法保持空速');return}
    paint()
    toast(f.auto?'自动油门 · 保持 '+f.holdLabel:'手动油门 · '+pct(100*f.throttle))
  }
  function paint(){
    put('fuelAmount',pct(f.fuelFraction*100))
    summary.classList.toggle('low',f.fuelFraction<.15||f.starved)
    hold.setAttribute('aria-pressed',String(f.auto))
    put('holdValue',f.auto?f.holdLabel:'定速')
    put('cas',Math.round(f.cas)+' KT')
    if(panel.hidden)return
    put('tasRead',Math.round(f.speed*3.6)+' km/h')
    put('casRead',Math.round(f.cas)+' KT')
    put('systemsMode',f.assisted?'连续旋转':'原始解算')
    put('airRead',f.temperature?'ISA '+(f.temperature>0?'+':'')+f.temperature+' °C':'标准大气')
    put('fuelRead',Math.round(f.fuelKg)+' kg')
    put('flowRead',f.flow.toFixed(2)+' kg/s')
    put('timeRead',f.flow>.01?'约 '+Math.min(999,Math.round(f.fuelKg/f.flow/60))+' min':'—')
    put('massRead',(f.mass/1000).toFixed(2)+' t')
    put('limitRead',f.limitG.toFixed(2)+' G')
    put('cgRead',(f.cg.z*100).toFixed(1)+' cm')
    put('powerRead',Math.round(f.specificPower)+' m/s')
    put('twRead',f.thrustWeight.toFixed(2))
    put('thrustRead',(f.netThrust/1000).toFixed(1)+' kN')
    put('grossRead',(f.grossThrust/1000).toFixed(1)+' kN')
    put('ramRead',(f.ramDrag/1000).toFixed(1)+' kN')
    put('egtRead',Math.round(f.egt)+' °C')
    put('nativeRead',f.load.toFixed(2)+' G')
    put('extraRead',(f.extraG>0?'+':'')+f.extraG.toFixed(2)+' G')
    put('geRead',f.groundFactor<.99999?'生效':'—')
    for(const [id,n] of [['n1',f.n1],['n2',f.n2]]){
      put(id,n.toFixed(1)+'%')
      el(id+'bar').style.transform='scaleX('+Math.min(1,n/105)+')'
    }
    el('fuelFill').style.transform='scaleX('+f.fuelFraction+')'
    for(const b of presets)b.setAttribute('aria-pressed',String(+b.dataset.fuel===f.fuelPreset))
  }
  for(const b of presets)b.onclick=()=>fuel(+b.dataset.fuel)
  el('systemsClose').onclick=()=>show(false)
  summary.onclick=()=>show(panel.hidden)
  hold.onclick=toggle
  return {paint,show,toggle,fuel,togglePanel:()=>show(panel.hidden)}
}
