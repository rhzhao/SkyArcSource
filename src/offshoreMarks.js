import {Forge,tau,sides,white,iron,ink,ice,glass,light,gold,red,green} from './offshoreKit.js'
import {mark} from './offshoreVessels.js'

export function navigationMark(type,close){
  const f=new Forge()
  const c=[red,green,gold,gold][type]
  if(type<2){
    if(!close)return mark(type===1)
    const g=mark(type===1)
    for(const [k,name] of [['pos','position'],['paint','paint'],['norm','normal']])f[k].push(...g.attributes[name].array)
    f.index.push(...g.index.array)
  }else{
    // North cardinal pair and yellow special marks with an X-shaped top.
    f.cone(ink,-1.94,1.728,.26,3.176)
    f.cone(gold,.26,3.176,1.864,3.109)
    f.cone(gold,1.864,3.109,2.573,2.157)
    f.cone(type===2?ink:gold,2.57,1.681,6.21,1.257)
    f.pipe(iron,0,6.16,0,1.84,.275)
    f.pipe(gold,0,7.19,0,.246,2.48)
    f.pipe(light,0,7.09,0,.623,1.36)
    if(type===2){
      f.cone(ink,8.12,1.117,9.892,.06)
      f.cone(ink,10.02,1.117,11.792,.06)
    }else for(const s of sides)f.rod(gold,[s*1.239,8.1,0],[-s*1.239,10.61,0],.457)
  }
  if(close){
    f.torus(ink,0,1.436,0,type<2?3.231:3.018,.199,Math.PI/2)
    f.torus(ice,0,2.575,0,2.283,.079,Math.PI/2)
    for(let i=0;i<16;i++){
      const a=i*tau/16,p=(r,y)=>[Math.sin(a)*r,y,Math.cos(a)*r]
      f.pipe(iron,...p(2.06,2.64),.072,.171)
      f.tube(c,p(3.295,1.62),p(2.21,2.473),.067)
      if(i%4===0){
        f.torus(iron,...p(2.243,2.796),.246,.051,0,a)
        if(type>1){
          f.box(white,...p(1.517,4.73),1.69,.156,1.777,-.565,a)
          f.box(glass,...p(1.598,4.871),1.54,.073,1.639,-.565,a)
        }
      }
    }
    const h=type<2?9.464:7.111
    for(let j=0;j<5;j++)f.torus(ice,0,h-.448+j*.222,0,.659,.038,Math.PI/2)
    for(const s of sides){
      f.pipe(iron,s*.668,h,0,.054,1.348)
      f.pipe(iron,0,h,s*.668,.054,1.348)
    }
    if(type<2){
      f.ladder(white,.317,2.569,1.558,5.598,.573,.39)
      for(let i=0;i<4;i++){
        const a=tau*i/4
        for(let j=0;j<5;j++){
          const r=1.476+(j-2)*.219
          f.box(ice,Math.sin(a)*r,6.619-(j-2)*.157,Math.cos(a)*r,1.609,.027,.039,-.62,a)
        }
      }
    }
  }
  return f.geometry()
}
