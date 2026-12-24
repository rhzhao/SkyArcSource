import {white,alum,steel,frame,navy,glass,ink,gold,red,aqua,tau} from './apronKit.js'
import {sides} from './apronModules.js'

const orange=[1,.29,.044],blue=[.059,.34,.73],lime=[.51,.74,.08]
const types=['executiveTrijet','floatTwin','rescueRotorcraft','sailplane','twinBoom','canard','radialBush','flyingBoat']

// A section has a centre, leading and trailing edges and a raised shoulder.
// Share a station between the wing's upper skin, underside and flap return.
function aerofoil(k,side,sections,body,tip){
  let previous
  for(let j=0;j<sections.length;j++){
    const [span,h,rear,front,t]=sections[j],z=span*side
    const chord=front-rear
    const next=[[rear,h,z],[rear+.27*chord,h+t*.63,z],[front-.31*chord,h+t,z],
      [front-.07*chord,h+t*.74,z],[front,h+.31*t,z],[front-.08*chord,h-.24*t,z],
      [rear+.26*chord,h-.28*t,z],[rear,h-.08*t,z]]
    if(previous){
      const cap=j===sections.length-1
      for(let i=0;i<8;i++){
        const v=(i+1)%8,c=cap?tip:i===0?alum:i>=5?steel:body
        const p=[previous[i],next[i],next[v],previous[v]]
        k.panel(...(side<0?p.reverse():p),c)
      }
      k.pipe(previous[1],next[1],.036,frame,6)
      if(cap){
        for(let j=0;j<3;j++)k.panel(next[j],next[j+1],next[6-j],next[7-j],tip)
        k.drum(front-.12*chord,h+.61*t,z,.067,.139,side===1?aqua:red,8,'z')
      }
    }
    previous=next
  }
}
function fin(k,x,y,z,h,depth,color){
  for(const side of sides){
    const w=z+side*.084
    k.panel([x,y,w],[x+depth,y,w],[x+.51*depth,y+h,w],[x-.25*depth,y+h,w],color)
    k.panel([x-.16*depth,y+.72*h,w+side*.013],[x+.64*depth,y+.72*h,w+side*.013],
      [x+.58*depth,y+.82*h,w+side*.013],[x-.19*depth,y+.82*h,w+side*.013],white)
  }
  k.beam([x,y,z],[x-.25*depth,y+h,z],.146,.186,steel)
  k.beam([x+depth,y,z],[x+.51*depth,y+h,z],.151,.176,alum)
  k.box(x+.13*depth,y+h,z,.79*depth,.116,.19,color)
}
function propeller(k,x,h,z,r,count,tint){
  k.lathe('x',x,h,z,[[-.38,.33],[.11,.32],[.32,.21],[.46,0]],[steel,tint,alum])
  for(let i=0;i<count;i++){
    const a=i*tau/count+.73
    const p=(d,da,dx)=>[x+dx,h+r*d*Math.cos(a+da),z+r*d*Math.sin(a+da)]
    k.panel(p(.13,-.27,0),p(.94,-.051,0),p(.96,.08,.08),p(.13,.37,.09),ink)
    k.panel(p(.94,-.051,0),p(1,-.03,.01),p(1,.083,.096),p(.96,.08,.08),gold)
    k.pipe(p(.1,0,.022),p(.39,0,.026),.065,steel)
  }
}
function rotorcraft(k){
  const b=k.box
  k.lathe('x',0,2.37,0,[[-7.8,.129,1.14],[-6.1,.24,.81],[-2.45,.57,.22],[-1.45,1.17,0,1.26],
    [.66,1.32,0,1.49],[1.85,1.24,-.06,1.36],[2.92,.87,-.33,.94],[3.37,.39,-.49,.56],[3.48,0,-.56]],
    [red,white,orange,orange,navy,glass,navy,steel],22)
  fin(k,-7.82,2.81,0,2.08,1.27,orange)
  for(const s of sides){
    k.lathe('x',-.91,3.61,.51*s,[[-1.32,.29],[-.81,.49],[.98,.52],[1.32,.31],[1.16,.21],[1.14,0]],
      [steel,white,orange,frame,ink])
    for(let i=0;i<6;i++)b(-1.81+.14*i,3.62,1.004*s,.069,.31,.034,frame)
    for(let i=0;i<2;i++){
      const x=-1.17+.93*i
      b(x,2.76,s*1.253,.913,1.31,.135,white)
      b(x,2.84,s*1.337,.767,1.036,.07,glass)
      b(x+.25,2.04,s*1.285,.24,.071,.068,frame)
    }
    for(const d of sides){
      k.pipe([d*1.31,1.57,.75*s],[d*1.39,.19,1.52*s],.107,frame)
      k.pipe([d*1.39,.19,1.52*s],[d*1.52,.16,1.52*s],.117,steel)
    }
    k.pipe([-2.39,.132,s*1.52],[2.38,.132,s*1.52],.112,frame,12)
    k.pipe([2.38,.132,s*1.52],[2.82,.43,s*1.52],.109,frame,12)
    k.pipe([.85,3.62,.39*s],[2.74,2.76,.96*s],.086,white)
    k.pipe([2.74,2.76,.96*s],[3.38,2.11,.35*s],.062,white)
    k.beam([-6.29,3.08,0],[-6.71,3.15,s*1.64],.143,.62,orange)
  }
  k.drum(0,4.39,0,.158,1.13,steel)
  k.drum(0,4.98,0,.57,.29,alum)
  for(let i=0;i<5;i++){
    const a=i*tau/5+.38,pt=(r,off,h)=>[r*Math.cos(a)-off*Math.sin(a),h,r*Math.sin(a)+off*Math.cos(a)]
    k.pipe(pt(.12,0,4.98),pt(1.26,0,4.98),.093,steel)
    k.pipe(pt(.19,0,4.15),pt(.81,.15,4.95),.048,alum)
    k.beam(pt(.97,0,4.99),pt(6.51,.14,4.79),.067,.38,frame)
    k.beam(pt(6.51,.14,4.79),pt(6.96,.29,4.74),.067,.37,gold)
  }
  k.drum(-7.38,3.99,.27,.214,.48,steel,12,'z')
  for(let i=0;i<4;i++){
    const a=i*tau/4+.54
    k.beam([-7.38,3.99,.53],[-7.38+1.23*Math.cos(a),3.99+1.23*Math.sin(a),.53],.141,.081,ink)
  }
}
function buildAircraft(k,id){
  if(id===2){rotorcraft(k);return}
  const jet=id===0,floats=id===1,glider=id===3,boom=id===4,canard=id===5,bush=id===6,boat=id===7
  const body=[white,gold,orange,white,alum,white,lime,red][id]
  const trim=[navy,red,white,orange,blue,aqua,ink,white][id]
  const y=floats?2.72:boat?2.33:jet?2.21:glider?.79:1.63
  const rear=jet?-9.61:boat?-7.32:glider?-6.56:boom||canard?-2.09:-4.94
  const nose=jet?9.39:boat?6.74:glider?3.61:4.39
  const radius=jet?1.21:boat?1.39:glider?.469:.847
  const b=k.box
  k.lathe('x',0,y,0,[[rear,0,.39],[rear*.94,.19,.39],[rear*.69,.46*radius,.25],
    [rear*.31,.98*radius,0],[nose*.48,radius,0],[nose*.77,radius*.83,-.09],
    [nose*.93,radius*.45,-.18],[nose,0,-.19]],[steel,trim,body,body,body,body,alum],20)
  if(!boom&&!canard)fin(k,rear*.967,y+.31,0,jet?3.86:boat?3.44:2,jet?3.19:2.02,trim)
  k.lathe('x',0,y+radius*.66,0,[[nose*.08,.38*radius,0,.12],[nose*.28,.81*radius,.11,.62],
    [nose*.56,.76*radius,.096,.52],[nose*.79,.48*radius,-.19,.11]],[trim,navy,glass],18)
  for(const s of sides){
    const span=[9.51,7,0,11.77,7.74,5.41,6.78,10.26][id]
    const h=jet?y-.56:boat?y+1.56:bush||floats||boom?y+1.04:y-.14
    const sweep=jet?4.33:canard?2.19:glider?.89:1
    const root=canard?-1.99:jet?-3.5:-1.42,chord=jet?4.98:glider?1.34:boat?3.51:2.52
    aerofoil(k,s,[[.22,h,root,root+chord,.29],[span*.52,h+.17,root-sweep*.39,root+chord*.71-sweep*.39,.22],
      [span*.91,h+.52,root-sweep*.9,root+.46*chord-sweep*.9,.16],
      [span,h+.61,root-sweep,root+.41*chord-sweep,.12]],body,trim)
    if(jet||canard)fin(k,root-sweep,h+.56,span*s,1.12,1.94,trim)
    const t=canard?nose*.61:boom?-5.94:rear*.96
    const ht=y+(glider?2.27:jet?3.92:boom?.51:.63)
    aerofoil(k,s,[[0,ht,t,t+1.44,.143],[2.51,ht+.11,t-.54,t+.31,.093],[2.84,ht+.12,t-.59,t+.21,.081]],body,trim)
    for(let i=0;i<(jet?8:boat?5:glider?0:2);i++){
      const x=jet?-2+i*.813:boat?-1.62+i*.75:-.68+i*.77
      k.lathe('z',x,y+.147,s*radius*.944,[[-.078,.22,0,.282],[.078,.22,0,.282],[.11,.178,0,.23],[.09,0]],
        [alum,steel,glass],12)
      if(s<0)k.lathe('z',x,y+.147,s*radius*.944,[[-.09,0],[-.11,.178,0,.23],[-.078,.22,0,.282]],[glass,steel],12)
    }
    const r=radius
    k.pipe([nose*.29,y+.62*r,r*s*.77],[nose*.27,y+.66*r+.69,.14*s],.052,alum)
    k.pipe([nose*.57,y+.61*r,r*s*.77],[nose*.55,y+.66*r+.59,.12*s],.059,body)
    if(boom){
      k.lathe('x',0,y+.51,s*2.31,[[-6.16,.08],[-5.32,.16],[-.44,.41],[1.36,.38],[1.93,0]],body)
      fin(k,-6.18,y+.61,s*2.31,1.8,1.64,trim)
    }
    if(boat||floats||boom){
      const d=(boat?3.72:boom?2.31:2.77)*s
      k.lathe('x',0,h,d,[[-2.06,.18],[-.41,.54],[1.88,.62],[2.34,.54],[2.43,.23]],[white,body,trim,navy])
      propeller(k,2.51,h,d,1.58,4,ink)
    }
    if(floats||boat){
      const d=(floats?1.58:4.63)*s,h0=floats?.55:1.68
      k.lathe('x',0,h0,d,[[-3.59,0,.17],[-2.45,.39,0,.43],[1.65,.43,0,.49],[3.31,.34,.19],[3.81,0,.46]],
        [trim,white,alum,white])
      for(const f of sides)k.pipe([f*1.37,h0+.29,d],[f*1.21,boat?h:y,boat?d:.56*s],.09,steel)
    }
    if(boat||floats||bush)k.pipe([0,y-.46,s*.5],[-.26,h+.09,s*4.36],.093,alum)
    if(floats){
      for(const dx of [-1.14,1.18]){
        b(dx,.139,1.58*s,.91,.179,1.06,steel)
        for(const f of sides)k.drum(dx,.154,1.58*s+.52*f,.136,.13,ink,10,'z')
      }
    }
    if(!floats&&!glider){
      const u=bush?.95:-.47,v=s*(jet?2.44:boat?1.74:1.38),r=jet||boat?.42:bush?.55:.34
      k.pipe([u,h-.04,v],[u,r+.05,v],.097,steel)
      k.pipe([u,r+.05,v],[.61,y-.25,s*.59],.068,alum)
      k.lathe('z',u,r+.04,v,[[-.19,0],[-.19,r*.65],[-.13,r],[.13,r],[.19,r*.65],[.19,0]],[alum,ink,ink,ink,alum])
    }
    if(jet){
      k.beam([-4.7,y+.17,s*.56],[-4.74,y+.36,s*2],.29,1.14,steel)
      k.lathe('x',-5.18,y+.46,2.24*s,[[-2.44,.42],[-1.92,.62],[1.66,.81],[1.87,.73],[1.82,.61],[.97,.45],[.97,0]],
        [steel,trim,alum,white,frame,ink],18)
    }
  }
  if(jet)k.lathe('x',-7.54,y+1.66,0,[[-2.16,.39],[-1.36,.61],[1.81,.74],[2.04,.68],[1.98,.55],[1.22,0]],[steel,white,alum,frame,ink])
  if(canard)propeller(k,rear-.17,y,0,1.47,5,trim)
  if(bush){
    for(let j=0;j<9;j++){
      const a=j*tau/9
      k.pipe([nose-.99,y,0],[nose-.99,y+.92*Math.sin(a),.92*Math.cos(a)],.195,frame,12)
    }
    k.hoop('x',nose-.94,y,0,.95,.083,steel)
    propeller(k,nose+.039,y,0,1.44,3,trim)
  }
  if(!floats){
    const u=glider?.51:bush?-4.01:nose*.66,r=glider?.19:.286
    k.pipe([u,y-.21,0],[u,.32,0],.081,steel)
    k.drum(u,r+.038,0,r,.235,ink,14,'z')
  }
  if(boat)k.lathe('x',0,1.41,0,[[-4.31,0,.45],[-1.74,.89,0,.82],[3.11,1.12,0,.98],[6.07,0,.64]],white)
}
export function westFleet(m){
  types.forEach((type,id)=>m.define(type,k=>buildAircraft(k,id)))
  for(let i=0;i<19;i++){
    const z=i<9?5808+i*36:6180+(i-9)*38
    const name=types[(i*3+2)%8]
    const x=name==='rescueRotorcraft'?1010:1010+(i%3-1)*1.24
    m.place(name,x,24.04,z,1650,i%2?.09:-.08,[1,1,1],i%3===0?[1,.95,.89]:[.94,.98,1])
    m.record('aircraft',name,x,z)
  }
}
