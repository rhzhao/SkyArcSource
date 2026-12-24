import {F} from './urbanMaterial.js'
import {pearl,stone,steel,metal,ink,gold,aqua,oxide} from './urbanSkyline.js'
import {closest,offset,dist} from './urbanPlan.js'

const sides=[-1,1], amber=[1,.721,.306], enamel=[.86,.346,.109]
export const isDeck=(road,p)=>road.express?
  p.z> -466&&p.z<5375&&Math.abs(p.z-3510)>276:
  road.name==='Port steps'&&p.z< -281&&p.x>3134

// Two girder webs continue through the curves. All stations come from the
// road itself, including lane slope, curb positions and stay anchor points.
export function viaduct({add:b,fine:s,beam},roads,blocks,ground){
  const stats={length:0,spans:0,stays:0,towers:0,piers:0}
  for(const road of roads){
    if(!road.express&&road.name!=='Port steps')continue
    const {width,path}=road,W=width*.5+(road.rank===2?4.6:3.14)
    const stations=road.express?[closest(path,2347,908),closest(path,2370,538)]:[]
    let last=-100
    for(let i=1;i<path.length;i++){
      const p=path[i],a=path[i-1]
      if(!isDeck(road,p))continue
      const x=(p.x+a.x)/2,z=(p.z+a.z)/2,y=(p.y+a.y)/2,l=dist(a,p)
      stats.length+=l
      const yaw=Math.atan2(p.x-a.x,p.z-a.z),c=Math.cos(yaw),d=Math.sin(yaw)
      const tilt=-Math.atan2(p.y-a.y,l)
      function strip(dx,dy,w,h,col,mode=0,fn=b){
        fn(x+c*dx,y+dy,z-d*dx,w,h,l+.14,col,mode,'box',yaw,0,tilt)
      }
      strip(0,-.91,2*W,1.51,stone)
      strip(0,-2.7,1.18*W,2.42,steel)
      blocks.push([x,z,W,l/2,y+.8,y-4,c,d])
      if(!p.open)for(const k of sides){
        strip(k*(W-.28),.61,.56,1.02,pearl)
        strip(k*(W-.01),-.92,.24,.62,road.express?aqua:oxide)
        strip(k*(W-.25),1.68,.13,.16,metal,0,s)
        strip(k*W*.598,-2.63,.48,2.27,steel)
        strip(k*(W-.13),1.09,.22,.1,amber,F.lamp,s)
        const u=offset(p,k*(W-.25))
        s(u.x,p.y+1.36,u.z,.15,.64,.16,steel)
      }
      const channel=stations.some(t=>Math.abs(t.d-p.d)<181)
      if(!channel&&i-last>=(road.express?10:6)){
        last=i
        const bed=Math.max(-3,ground(p.x,p.z)-1)
        const h=p.y-bed
        if(h<10)continue
        stats.piers++
        b(x,bed+.5*(h-9),z,6,Math.max(1,h-8),5.4,stone,F.plain,'box',yaw)
        b(x,p.y-4.68,z,1.45*W,1.74,5.86,pearl,0,'box',yaw)
        b(x,bed+1.89,z,11,5.08,9,steel,0,'octagon',yaw)
        for(const k of sides)beam(x,p.y-12,z,x+k*c*.54*W,p.y-5,z-k*d*.54*W,3.42,stone)
        blocks.push([x,z,4.6,3.5,p.y-3,bed,c,d])
      }
    }
    for(const t of stations){
      stats.towers++
      const h=t.y,top=h+116
      const bearing=t.yaw
      function post(d,y,w,H,L,col,mode=0){
        const p=offset(t,d)
        b(p.x,y,p.z,w,H,L,col,mode,'box',bearing)
      }
      post(0,h-6,46,4.3,12,pearl)
      post(0,1,53,6.4,22,steel)
      post(0,4.53,51,1.33,20,enamel)
      for(const k of sides){
        const foot=offset(t,k*19),tip=offset(t,k*4)
        post(k*19,h/2,7,h,10.5,pearl)
        beam(foot.x,h-6,foot.z,tip.x,top,tip.z,5.86,pearl)
        beam(foot.x+3.05*t.nz,h-6,foot.z-3.05*t.nx,tip.x+3.05*t.nz,top,tip.z-3.05*t.nx,1.21,oxide)
        post(k*4,top+2.9,5.85,6.1,6.1,oxide)
        post(k*4,top+6.63,1.44,1.33,1.74,amber,F.lamp)
        blocks.push([foot.x,foot.z,4,5,h,0,t.nx,-t.nz])
        for(let j=0;j<12;j++){
          const f=(j+.5)/12,v=offset(t,k*(19-15*f))
          blocks.push([v.x,v.z,3.66,3.4,h+116*(j+1)/12,h+116*j/12,t.nx,-t.nz])
        }
        for(let j=0;j<13;j++)for(const sign of sides){
          const anchor=path[t.index+sign*(5+Math.round(j*1.71))]
          const end=offset(anchor,k*(W+.38)),rise=63+j*4.16
          const head=offset(t,k*(19-15*(rise+6)/122))
          beam(head.x,h+rise,head.z,end.x,anchor.y-.34,end.z,.448,j%4===0?amber:pearl)
          b(end.x,anchor.y-.5,end.z,1.05,1.23,1.36,oxide,0,'box',anchor.yaw)
          stats.stays++
        }
      }
      post(0,top-6,10,2.42,5.62,steel)
      post(0,top-4.56,10,.5,5.8,amber,F.lamp)
    }
    if(stations.length)stats.spans++
    // Green overhead panels, arrow chevrons and lane markers.
    for(let j=49;j<path.length-24;j+=119){
      const p=path[j]
      if(p.open||!road.express||stations.some(t=>Math.abs(t.index-j)<6))continue
      const part=(d,Y,v,w,h,l,col,m=0,roll=0)=>{
        const u=offset(p,d)
        s(u.x-p.nz*v,p.y+Y,u.z+p.nx*v,w,h,l,col,m,'box',p.yaw,roll)
      }
      part(0,8.03,0,24,.55,.83,metal)
      for(const k of sides){
        part(k*11.46,4,0,.41,8.04,.42,steel)
        part(k*5.52,7.87,0,7.01,2.91,.96,pearl)
        part(k*5.52,7.88,0,6.84,2.74,1.06,k>0?aqua:ink)
        for(let i=0;i<3;i++)part(k*5.52-.69,8.62-i*.58,0,3.8-.77*i,.222,1.1,pearl)
        for(const a of sides)part(k*5.52+2.18+a*.35,7.92,0,.24,1.19,1.15,pearl,0,a*.67)
      }
    }
  }
  stats.length=Math.round(stats.length)
  return stats
}
