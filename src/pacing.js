// Sample displayed frame intervals, independently of the 120 Hz simulation.
export class FramePacing {
  constructor(){
    this.samples=new Float32Array(256)
    this.reset()
  }
  reset(){
    this.factor=1
    this.restart()
  }
  restart(){
    this.count=this.ms=this.slow=this.fast=0
    this.skip=true
  }
  sample(seconds,automatic){
    if(this.skip){this.skip=false;return false}
    if(!Number.isFinite(seconds)||seconds<=0||seconds>.5){this.restart();return false}
    this.samples[this.count++]=seconds*1000
    this.ms+=seconds*1000
    if(this.ms<1000&&this.count<this.samples.length)return false
    this.fps=this.count*1000/this.ms
    this.p95=this.samples.subarray(0,this.count).sort()[Math.ceil(this.count*.95)-1]
    this.ms=this.count=0
    if(automatic){
      // Require persistent misses. A single shader compile should not blur the scene.
      this.slow=this.fps<55||this.p95>25?this.slow+1:0
      this.fast=this.fps>58&&this.p95<19?this.fast+1:0
      let next=this.factor
      if(this.slow>=2)next=Math.max(.62,this.factor-(this.fps<42?.14:.08))
      else if(this.fast>=6)next=Math.min(1,this.factor+.04)
      if(next!==this.factor){
        this.factor=Math.round(next*100)/100
        this.restart()
      }
    }
    return true
  }
}

export function renderScale(quality,touch,dpr,width,height,factor){
  const ratio=quality===1?.86:quality===2?Math.min(dpr*1.3,2):Math.min(touch?1.5:1.67,Math.max(1,dpr*1.24))
  const pixels=quality===2?5000000:quality===1?1220000:touch?1080000:2960000
  return Math.min(ratio,Math.sqrt(pixels/Math.max(1,width*height)))*(quality===0?factor:1)
}
