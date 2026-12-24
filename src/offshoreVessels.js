import {shell,promenade,cargoDeck,container,rigging} from './offshoreDeck.js'
import {Forge,sides,tau,white,ice,grey,iron,ink,navy,teal,gold,orange,red,green,glass,signal,light,wood,canvas} from './offshoreKit.js'

// Longitudinal stations of the hull from transom to stem. Offset the
// waterline abaft the stem and narrow the bilge below the boot stripe.
export function hull(f,len,beam,H,c,deck,trim){
  const stations=[[-.5,.744,1],[-.46,.886,.979],[-.387,.981,.952],[-.238,1,.949],
    [.18,1,.948],[.276,.972,.985],[.347,.862,1.05],[.402,.682,1.135],
    [.453,.409,1.228],[.486,.163,1.282],[.5,.007,1.305]]
  if(f.close)return shell(f,len,beam,H,c,deck,trim,stations)
  let before
  for(const [u,r,h] of stations){
    const z=len*u,w=r*beam*.5,y=H*h
    const rake=len*.039*Math.max(0,(u-.18)/.32)
    const section=sides.map(s=>[[s*w*.59,-H*.658,z-rake],[s*w*.857,H*.107,z-rake*.776],
      [s*w*.881,H*.164,z-rake*.67],[s*w*.978,y-H*.177,z-rake*.164],
      [s*w*.99,y-H*.101,z-rake*.073],[s*w,y,z]])
    for(let k=0;k<5;k++){
      const paint=[red,ink,c,trim,c][k]
      if(before)for(let j=0;j<2;j++){
        const a=before[j],b=section[j]
        f.face(paint,a[k],b[k],b[k+1],a[k+1])
      }
      if(!before||u===.5){
        const [l,r]=section
        f.face(paint,l[k],r[k],r[k+1],l[k+1])
      }
    }
    if(before){
      f.face(deck,before[0][5],before[1][5],section[1][5],section[0][5])
      for(const i of [0,1]){
        const a=before[i][5],b=section[i][5]
        f.rod(white,a,b,.235)
        if(u>.276||u<-.238){
          const top=v=>[v[0],v[1]+1.3,v[2]]
          f.rod(ice,a,top(a),.142)
          f.rod(ice,top(a),top(b),.166)
        }
      }
    }
    before=section
  }
}
function bridge(f,w,y,z){
  f.box(white,0,y,z,w,1.28,10.42)
  f.box(glass,0,y+1.97,z,w-.44,3.16,9.39)
  f.box(white,0,y+3.67,z,w+.25,.85,10.19)
  for(let i=-5;i<=5;i++)f.box(ice,w*i*.088,y+2.09,z+4.716,.217,2.74,.27)
  for(const side of sides){
    f.box(side===1?green:red,side*(w*.5-.27),y+4.64,z+.511,1.14,.896,1.32)
    f.box(white,side*(w*.5-.27),y+2.06,z,.367,3,.54)
  }
  f.pipe(iron,0,y+8,z-1,.331,8.91)
  f.box(ice,0,y+9.05,z-1,7.46,.261,.417)
  f.box(white,0,y+6.37,z-1,4.73,.539,1.56)
  f.ball(signal,0,y+12.56,z-1,.495)
  for(const s of sides){
    f.rod(iron,[s*5,y+3.69,z-1],[0,y+11.77,z-1],.136)
    f.ball(ice,s*7.11,y+4.74,z-1,1.37)
  }
}

export function ferry(close=true){
  const f=new Forge()
  f.close=close
  hull(f,132,24.6,8.61,navy,ice,teal)
  f.box(white,0,9.27,-5.3,23.93,3.52,102)
  for(let j=0;j<3;j++){
    const y=10.55+j*3.882,z=-5.13+j*.43,w=23.42-j*1.39,d=99.32-j*6.72
    f.box(white,0,y,z,w,1.43,d)
    f.box(white,0,y+2.29,z,w-.47,3.02,d-.93)
    f.box(j===1?teal:ice,0,y+3.71,z,w+.47,.49,d+.61)
    f.box(glass,0,y+2.36,z+d/2-.32,w-2,1.87,.67)
    for(const side of sides){
      const x=side*(w*.5-.146)
      f.box(glass,x,y+2.19,z,.302,1.83,d-4.42)
      for(let i=-10;i<=10;i++){
        const p=z+i*(d-4.75)/20
        f.box(i%6===0?white:ice,x+side*.13,y+2.17,p,.24,2.103,i%6===0?1.61:.416)
      }
      f.rod(white,[x,y,z+d*.5],[x,y+3.87,z+d*.5-3.015],.92)
    }
  }
  // Lower lounge windows, breakwater on forecastle, and mooring winches.
  for(const s of sides){
    for(let i=0;i<17;i++)f.box(glass,s*12.006,9.35,-40+i*4.87,.23,.891,2.71)
    f.box(ice,s*5.31,11.03,49.55,9.69,2.64,.43,0,s*.269)
    f.pipe(iron,3.51*s,10.48,54.26,1.03,1.564)
    f.rod(white,[s*1.65,11.01,61],[0,17.12,61],.172)
    for(let i=0;i<4;i++){
      const z=-35.6+i*12.27
      f.box(iron,s*11.54,13.99,z,1.17,1.433,9.92)
      f.ball(orange,s*12.231,14.63,z,1.52,1.35,4.37)
      f.ball(white,s*12.231,14.072,z,1.584,.799,4.45)
      for(const j of sides)f.rod(white,[s*10,18.67,z+j*3.03],[s*12.72,15.32,z+j*3.03],.3)
    }
  }
  f.box(wood,0,22.11,-9.4,20.19,.57,77.55)
  f.box(white,0,22.74,22.24,19.71,3.31,21.61)
  bridge(f,25.47,24.41,29.26)
  // Sloped twin funnels with a contrasting stripe and exhaust pipes.
  for(const side of sides){
    const x=side*4.21
    f.box(navy,x,27.11,-16.35,6.41,11.48,10.42,-.242)
    f.box(teal,x,28.52,-16.69,6.58,2.53,10.56,-.242)
    f.box(white,x,30.55,-17.19,6.58,1.51,10.63,-.242)
    for(const j of sides)f.pipe(ink,x+j*1.24,32.13,-18.27,1.026,2.96)
    for(let i=0;i<7;i++){
      const z=-43.54+i*4.21
      f.box(white,side*8.37,22.85,z,1.99,.95,2.64)
    }
    f.pipe(white,side*6.563,23.28,5.81,1.87,2.15)
    f.ball(white,side*6.563,24.51,5.81,2.41)
  }
  if(close)promenade(f)
  return f.geometry()
}

export function freighter(close=true){
  const f=new Forge()
  f.close=close
  hull(f,178,31.27,11.71,iron,grey,red)
  const colors=[red,navy,teal,ice,gold,[.503,.183,.1],[.274,.439,.607]]
  for(let i=0;i<8;i++)for(let j=-3;j<=3;j++){
    const levels=2+((i*j+j+11)%3)
    for(let k=0;k<levels;k++){
      const color=colors[Math.abs((i*11+j*13+k*3+i*j)%colors.length)]
      const x=j*3.843,z=-47.16+13.754*i,y=13.21+k*3.422
      f.box([...color,5],x,y,z,3.784,3.394,13.53)
      if(close)container(f,x,y,z,i,j,k===levels-1,color)
      else if(i===7||i===0)for(const s of sides)
        f.box(ice,x+s*1.239,y,z+(i===7?6.79:-6.79),.119,3.257,.12)
    }
  }
  f.box(white,0,19.77,-66,25.25,17.91,14.78)
  for(const s of sides){
    for(let i=0;i<4;i++){
      const y=14.12+i*3.89
      f.box(glass,12.661*s,y,-66,.225,1.39,12.76)
      f.box(ice,12.67*s,y-1.53,-66,1.15,.573,15.52)
      for(let j=-3;j<=3;j++)f.box(glass,j*3.32,y,-58.61,2.096,1.626,.21)
    }
    f.ball(orange,s*12.858,18.21,-67,1.58,1.646,5.237)
    f.pipe(iron,s*6.48,14.54,62.79,1.388,1.781)
  }
  bridge(f,31.98,28.95,-62)
  f.box(red,0,23.57,-76.11,10.2,24.36,7.34)
  f.box(ink,0,35.79,-76.11,10.46,2.947,7.555)
  for(const s of sides)f.pipe(iron,s*2.433,37.5,-76.11,1.354,3.45)
  f.pipe(white,0,21.13,71.83,.398,15.73)
  f.box(white,0,25.492,71.83,9.37,.234,.36)
  f.ball(signal,0,29.14,71.83,.437)
  if(close)cargoDeck(f)
  return f.geometry()
}

// Cambered sails have a rounded belly and a progressively twisted leech.
export function yacht(close=true){
  const f=new Forge()
  f.close=close
  hull(f,26.3,6.26,2.63,white,wood,navy)
  f.box(ice,0,2.94,-1.723,4.531,1.125,9.74)
  f.box(glass,0,3.832,-1.192,4.05,1.22,6.92)
  f.box(white,0,4.52,-1.192,4.663,.448,7.467)
  f.pipe(white,0,18.54,1.92,.229,30.97)
  f.rod(iron,[0,5.32,1.92],[2.173,5.32,-11.614],.254)
  for(const s of sides){
    f.rod(iron,[0,33.68,1.92],[s*2.871,2.43,-2.69],.084)
    f.rod(iron,[0,33.68,1.92],[0,3.24,s*12.667],.079)
  }
  f.box(ice,0,22.15,1.92,6.92,.161,.193)
  for(const front of [false,true]){
    let last
    for(let j=0;j<=14;j++){
      const t=j/14,span=(front?10.29:13.51)*(1-t)
      const section=[]
      for(let i=0;i<=6;i++){
        const v=i/6,bulge=Math.sin(v*Math.PI)*span*.185
        const x=(front?-1:1)*(bulge+v*span*(.16+.092*t))
        section.push([x,(front?3.73:5.42)+(front?26.18:27.65)*t,1.92+(front?1:-1)*(.32+v*span)])
      }
      if(last)for(let i=0;i<6;i++){
        const col=j===3||j===12?teal:j===2?navy:j===13?orange:canvas
        if(j===14)f.face(col,last[i],last[i+1],section[i])
        else f.face(col,last[i],last[i+1],section[i+1],section[i])
      }
      last=section
    }
  }
  f.face(red,[0,34.03,1.95],[0,32.95,1.95],[3.36,33.39,.89])
  if(close)rigging(f)
  return f.geometry()
}

export function mark(starboard){
  const f=new Forge(),c=starboard?green:red
  f.cone(iron,-2.37,1.89,.08,3.34)
  f.cone(c,.08,3.34,1.58,3.34)
  f.hoop(ink,0,.769,0,3.331)
  f.cone(c,1.58,3.32,2.37,2.18)
  f.pipe(white,0,2.48,0,2.26,.23)
  f.pipe(c,0,3.73,0,1.051,2.55)
  f.pipe(white,0,4.12,0,1.092,.63)
  for(let i=0;i<4;i++){
    const a=tau*i/4
    const point=(r,y,j=0)=>[Math.sin(a+j)*r,y,Math.cos(a+j)*r]
    f.rod(c,point(1.773,2.54),point(.86,8.25),.212)
    f.rod(c,point(1.54,3.21),point(.86,8.14,Math.PI/2),.167)
    f.rod(ice,point(2.192,2.55),point(2.192,3.82),.113)
    f.box(iron,...point(1.396,6.45),1.773,.16,1.427,-.62,a)
    f.box(glass,...point(1.435,6.551),1.653,.129,1.314,-.62,a)
  }
  f.hoop(white,0,3.82,0,2.192)
  f.pipe(c,0,8.221,0,1.23,.467)
  f.pipe(ink,0,8.69,0,.744,.476)
  f.pipe([c[0],c[1],c[2],2],0,9.46,0,.672,1.265)
  f.pipe(iron,0,10.19,0,.791,.253)
  f.pipe(iron,0,10.78,0,.118,1.135)
  if(starboard)f.cone(c,11.24,1.033,13.42,.032)
  else f.pipe(c,0,12.047,0,.924,1.617)
  return f.geometry()
}
