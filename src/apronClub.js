import {alum,steel,frame,white,ink,gold,red,navy,aqua,tau} from './apronKit.js'

// Short-stay apron for island hops. Single-piston high wing, low-wing
// twin and tailwheel biplane share the cabin profile but have different
// cowls, landing gear, wing sections, cabins and bracing.
export function flyingClub(main,fine){
  function lightPlane(x,z,id,s){
    main.modules.record('aircraft',['highWing','lightTwin','biplane'][id],x,z)
    const twin=id===1,classic=id===2,canopy=classic?.44:.73
    const body=classic?gold:white,stripe=[red,aqua,navy][id]
    const y=24.055+1.48*s
    const pos=(u,v,w)=>[x+u*s,y+v*s,z+w*s]
    const bar=(a,b,r,c)=>fine.beam(pos(...a),pos(...b),r*s,r*s,c)
    const box=(u,v,w,l,h,d,c)=>fine.box(...pos(u,v,w),s*l,s*h,s*d,c)
    const profile=(u,v,w,stations,col,n=12)=>main.lathe('x',...pos(u,v,w),stations.map(p=>p.map(v=>v*s)),col,n)
    profile(0,0,0,[[-5.75,0,.32],[-5.28,.21,.26],[-3.35,.39,.18],[-1.08,.75,.03],
      [1.47,.77,.01],[2.69,.57,.05],[3.29,.42,.03],[3.48,0,.02]],
      [stripe,body,body,body,body,stripe,alum])
    profile(0,0,0,[[-1.71,.41,.42,.17],[-.62,.72,.55,canopy],[1.39,.69,.56,canopy],
      [2.39,.51,.46,.11]],[stripe,navy,ink])
    box(.29,canopy+.54,0,2.22,.12,.85,body)
    const fin=[[-5.61,.3],[-5.62,2.11],[-4.82,2.13],[-3.49,.31]]
    const leaf=(a,b,c,d,tint)=>main.panel(pos(...a),pos(...b),pos(...c),pos(...d),tint)
    for(const side of [-1,1]){
      leaf(...fin.map(([u,v])=>[u,v,side*.081]),stripe)
      leaf([-5.55,1.42,side*.092],[-5.56,1.61,side*.092],[-4.46,1.61,side*.092],[-4.32,1.42,side*.092],white)
      bar([-5.57,2.09,.08*side],[-4.85,2.09,.08*side],.11,body)
      bar([-5.59,.29,.08*side],[-5.57,2.09,.08*side],.11,body)
      bar([-.14,.49,.733*side],[-.14,canopy+.54,.39*side],.095,body)
      bar([1.34,.46,.712*side],[1.34,canopy+.54,.39*side],.106,body)
      bar([1.39,canopy+.51,.38*side],[2.42,.55,.46*side],.085,body)
      bar([-4.98,.22,.25*side],[-1.05,.03,.76*side],.109,stripe)
      bar([-1.05,.03,.76*side],[1.47,.03,.78*side],.109,stripe)
      bar([1.47,.03,.78*side],[2.68,.05,.57*side],.109,stripe)
      const wing=(h,span,tipHeight,front,rear,tail=false)=>{
        const p=(u,v,w)=>[u,v,w*side],half=tail?.092:.168
        const section=t=>{
          const v=h+(tipHeight-h)*t,w=span*t
          const start=rear+(tail?-.43:.36)*t,end=front-(tail?.81:.96)*t
          return [p(start,v,w),p(start+(end-start)*.65,v+half*(1-t*.47),w),p(end,v,w),p(start+.19,v-.064,w)]
        }
        for(const [f,t] of [[0,.84],[.84,1]]){
          const a=section(f),b=section(t)
          for(let k=0;k<4;k++)leaf(a[k],b[k],b[(k+1)%4],a[(k+1)%4],t===1?stripe:k===1?body:tail?alum:body)
          if(t===1)leaf(...b,stripe)
        }
        bar(p(rear+.45,h+.055,.41),p(rear+.56,tipHeight+.039,span),.048,steel)
        if(!tail)box(front-1.07,tipHeight+.068,span*side,.28,.15,.12,side===1?aqua:red)
      }
      wing(classic?.27:twin?-.23:1.27,twin?6.8:5.44,twin?.38:classic?.44:1.41,1.6,-.99)
      wing(.36,2.19,.53,-3.21,-5.45,true)
      if(classic){
        wing(1.79,5.63,1.94,1.96,-.54)
        for(const u of [-.16,1.04]){
          bar([u,.38,side*3.91],[u+.17,1.94,side*3.91],.11,stripe)
          bar([u,.55,side*.47],[u+.17,1.87,side*.89],.073,steel)
        }
        bar([-.12,.39,side*.54],[1.28,1.95,side*3.9],.037,frame)
      }else if(!twin)bar([.14,-.52,side*.55],[.74,1.28,side*3.61],.101,alum)
      const u=classic?.61:-.52,w=side*(twin?2.51:1.37)
      bar([u,-.35,twin?w:side*.54],[u,-1.15,w],.13,frame)
      bar([u+.49,-.38,twin?w:side*.53],[u,-1.15,w],.089,steel)
      fine.drum(...pos(u,-1.14,w),.34*s,.27*s,ink,12,'z')
      fine.drum(...pos(u,-1.14,w+.142*side),.166*s,.044*s,alum,10,'z')
      if(twin)profile(0,0,w,[[-1.84,0],[-1.2,.27],[.42,.58],[2.51,.56],[2.71,.43],[2.93,0]],[alum,body,stripe,white,steel])
    }
    const gear=classic?-4.88:2.15
    bar([gear,-.06,0],[gear,-1.22,0],.114,steel)
    fine.drum(...pos(gear,-1.23,0),.25*s,.17*s,ink,10,'z')
    for(const w of twin?[-2.51,2.51]:[0]){
      const u=twin?2.84:3.46,count=classic?2:3
      profile(u,0,w,[[-.13,.24],[.19,.23],[.49,0]],[alum,stripe])
      for(let i=0;i<count;i++){
        const a=i*tau/count+.62
        const v=(r,d)=>[u+.055,r*Math.cos(a+d),w+r*Math.sin(a+d)]
        leaf(v(.12,-.29),v(1.19,.01),v(1.19,.16),v(.12,.32),ink)
        leaf(v(1.19,.01),v(1.37,.036),v(1.37,.154),v(1.19,.16),classic?red:gold)
      }
    }
  }
  lightPlane(1291,6981,0,.98)
  lightPlane(1303,7006,1,1.28)
  lightPlane(1281,7031,2,.88)
  // Segregated equipment row: mobile GPU, workbench and ground cones.
  for(let i=0;i<3;i++){
    const x=1317,z=6983+i*25
    fine.box(x,24.83,z,2.06,1.11,3.32,i===1?white:gold)
    for(let j=-1;j<=1;j++)fine.box(x-1.07,24.94,z+j*.74,.112,.51,.49,frame)
    for(const side of [-1,1]){
      fine.drum(x+side,24.39,z,.33,.32,ink,9,'x')
      fine.beam([x+side*.81,24.49,z+1.5],[x,24.49,z+3.15],.11,.12,steel)
    }
    for(let j=0;j<5;j++){
      const u=x-6-j*3.91,p=z+9.85
      fine.box(u,24.11,p,.59,.14,.59,frame)
      fine.lathe('y',u,24.17,p,[[0,.28],[.39,.17],[.57,.112],[.79,.043]],[red,white,red],7)
    }
  }
}
