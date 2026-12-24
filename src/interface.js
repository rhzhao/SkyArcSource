const icons={
 map:'<path d="M3 5l6-2 6 3 6-2v15l-6 2-6-3-6 2Zm6-2v15m6-12v15"/>',
 mute:'<path d="M11 4 5.5 8.8H2v6.4h3.5L11 20zM16 9l6 6m0-6-6 6"/>',
 sound:'<path d="M11 4 5.5 8.8H2v6.4h3.5L11 20zM15 9q3 3 0 6m3-9q6 6 0 12"/>',
 expand:'<path d="M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5"/>',
 collapse:'<path d="M9 4v5H4m16 0h-5V4m0 16v-5h5M4 15h5v5"/>',
 keys:'<rect x="2" y="5" width="20" height="14" rx="3"/><path d="M6 9h.1M10 9h.1M14 9h.1M18 9h.1M6 12h.1M10 12h.1M14 12h.1M18 12h.1M9 15.3h6"/>',
 settings:'<path d="M4 6h6m4 0h6M4 12h11m4 0h1M4 18h1m4 0h11"/><circle cx="12" cy="6" r="2"/><circle cx="17" cy="12" r="2"/><circle cx="7" cy="18" r="2"/>',
 prev:'<path d="m15 5-7 7 7 7"/>',next:'<path d="m9 5 7 7-7 7"/>',close:'<path d="m5 5 14 14M5 19 19 5"/>',
 mountain:'<path d="m1.5 19 8-14 8 14zM13 11l3-4 6.5 12H17M6 11h7"/>',
 sun:'<circle cx="12" cy="12" r="4.4"/><path d="M12 1v2.5M12 20.5V23M1 12h2.5M20.5 12H23M4.2 4.2 6 6M18 18l1.8 1.8M4.2 19.8 6 18M18 6l1.8-1.8"/>',
 cloud:'<path d="M7 18h11a4.25 4.25 0 0 0 .2-8.5A6.3 6.3 0 0 0 6 9a4.6 4.6 0 0 0 1 9Z"/>',
 drag:'<rect x="5" y="1.5" width="14" height="21" rx="7"/><path d="M12 6v4"/>',
 takeoff:'<path fill="currentColor" stroke="none" d="M20.7 2.1c-1 .2-2.1 1-3.5 2.4l-4 4-9.6-2-2 2 7.7 3.9-4 4-3.1-.3-1.3 1.3 4 1.9 1.9 4 1.4-1.4-.4-3.1 4-4 3.9 7.7 2-2-2-9.6 4-4c1.5-1.5 2.3-3 2.3-4.2-.2-.5-.6-.7-1.3-.6Z"/>',
 pause:'<path stroke-width="3.7" d="M8 5v14M16 5v14"/>',
 camera:'<path d="M4 7h3l2-3h6l2 3h3a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2z"/><circle cx="12" cy="13" r="4"/>'
}
export const el=id=>document.getElementById(id)
export function icon(o,key,title){
  o.innerHTML='<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.7" aria-hidden="true">'+icons[key]+'</svg>'
  if(title)o.setAttribute('aria-label',title)
  o.title=o.getAttribute('aria-label')||''
}
document.querySelectorAll('[data-icon]').forEach(o=>icon(o,o.dataset.icon))
export class EngineSound{
  enabled=false
  toggle(){
    if(!this.ctx){
      const ctx=this.ctx=new AudioContext()
      const b=ctx.createBuffer(1,ctx.sampleRate*3,ctx.sampleRate),wave=b.getChannelData(0)
      for(let i=0;i<wave.length;i++)wave[i]=Math.random()*2-1
      const noise=ctx.createBufferSource(),lp=this.lp=ctx.createBiquadFilter()
      noise.buffer=b;noise.loop=true;lp.type='lowpass'
      this.master=ctx.createGain();this.master.gain.value=0
      noise.connect(lp).connect(this.master).connect(ctx.destination);noise.start()
      this.tones=[53,99,480].map((hz,i)=>{
        const source=ctx.createOscillator(),gain=ctx.createGain()
        source.frequency.value=hz;gain.gain.value=[.069,.042,.014][i]
        source.connect(gain).connect(this.master);source.start()
        return {source,hz}
      })
    }
    this.ctx.resume()
    this.enabled=!this.enabled
    icon(el('sound'),this.enabled?'sound':'mute',this.enabled?'关闭声音 M':'开启声音 M')
  }
  sync(f,active){
    if(!this.ctx)return
    const t=this.ctx.currentTime,p=f.power,boost=f.afterburn
    this.master.gain.setTargetAtTime(this.enabled&&active?.13+p*.29+.115*boost:0,t,.088)
    if(!this.enabled||!active)return
    this.lp.frequency.setTargetAtTime(230+p*980+f.speed*1.6+boost*1020,t,.134)
    for(const {source,hz} of this.tones)source.frequency.setTargetAtTime(hz*(1+p*1.63+boost*.21),t,.14)
  }
}
