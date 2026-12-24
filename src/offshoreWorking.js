import {Forge,sides,tau,white,ice,grey,iron,ink,navy,teal,gold,orange,red,glass,light,wood} from './offshoreKit.js'
import {mast,lifering,stair,vent,winch} from './offshoreDeck.js'
import {hull} from './offshoreVessels.js'

function cabin(f,w,y,z,d,c){
  f.box(c,0,y+1.41,z,w,2.84,d)
  f.box(glass,0,y+3.73,z,w+.128,2.02,d+.111)
  f.box(white,0,y+4.92,z,w+.881,.443,d+.869)
  for(const s of sides){
    for(let i=-2;i<=2;i++){
      f.box(white,s*(w*.5+.064),y+3.761,z+i*d*.249,.185,2.039,.17)
      f.box(ice,i*w*.249,y+3.761,z+s*(d*.5+.076),.179,2.031,.168)
    }
    f.box(c,s*w*.504,y+5.279,z+.419*d,.478,.397,.553)
    if(f.close){
      f.rail(ice,[s*w*.48,y+5.144,z-.468*d],[s*w*.48,y+5.144,z+.468*d],.785,1.266,.038)
      f.rail(ice,[-w*.48,y+5.144,z+s*.468*d],[w*.48,y+5.144,z+s*.468*d],.785,1.266,.038)
      f.box(ice,s*(w*.5+.034),y+1.247,z,1.0,2.488,1.167)
      f.box(glass,s*(w*.5+.542),y+1.736,z,.12,.912,.893)
      lifering(f,s*(w*.5+.184),y+1.49,z-.281*d,.367)
      vent(f,s*w*.246,y+5.156,z+.194*d,.583)
    }
  }
  mast(f,0,y+5.135,z-.167*d,6.76)
}

function netDrum(f,x,y,z,r){
  f.pipe(wood,x,y,z,r,3.453,0,Math.PI/2)
  for(const s of sides){
    f.pipe(iron,x+s*1.727,y,z,r*1.19,.181,0,Math.PI/2)
    f.box(orange,x+s*1.842,y-r*.591,z,.369,r*1.51,r*.76)
    if(f.close){
      f.torus(orange,x+s*1.844,y,z,r*1.139,.062,0,Math.PI/2)
      for(let j=0;j<7;j++){
        const a=tau*j/7,u=x+s*1.846
        f.tube(grey,[u,y,z],[u,y+r*Math.sin(a),z+r*Math.cos(a)],.058)
      }
    }
  }
  if(f.close)for(let j=0;j<14;j++)f.torus(j%5?wood:teal,x-1.49+j*.231,y,z,r,.103,0,Math.PI/2)
}

export function tug(close=true){
  const f=new Forge()
  f.close=close
  hull(f,32,11.08,3.39,navy,teal,orange)
  f.box(orange,0,4.846,3.11,8.301,3.257,10.559)
  cabin(f,7.51,6.45,3.11,7.837,white)
  f.box(ink,0,3.076,-16.13,7.173,1.38,.83)
  f.box(gold,0,5.752,-11.92,6.89,.41,.488)
  netDrum(f,0,4.856,-7.56,1.157)
  for(const s of sides){
    f.pipe(iron,s*3.24,7.411,-2.26,.872,8.223)
    f.pipe(orange,s*3.24,10.117,-2.26,.912,.976)
    f.pipe(ink,s*3.24,11.47,-2.26,.971,.703)
    f.pipe(gold,s*3.127,4.622,-11.92,.247,2.68)
    for(let j=0;j<7;j++){
      const z=-10.94+j*3.411,x=s*(5.416-(j===0?.28:0))
      if(close){
        f.torus(ink,x,2.16,z,.782,.391,0,Math.PI/2)
        f.wire(grey,[x,3.116,z-.69],[x,2.81,z+.59],.053,.35)
      }else f.box(ink,x,2.16,z,.798,1.74,1.72)
    }
    if(close){
      stair(f,s*4.627,3.228,-4.11,3.225,4.431,.884)
      winch(f,s*1.846,3.988,12.14,.744)
      f.torus(ice,s*3.24,11.83,-2.26,.955,.064,Math.PI/2)
      f.wire(wood,[s*1.19,5.419,-7.736],[s*.86,3.911,-15.82],.078,.529)
    }
  }
  return f.geometry()
}

export function trawler(close=true){
  const f=new Forge()
  f.close=close
  hull(f,42.8,11.961,4.219,teal,wood,white)
  cabin(f,8.218,4.399,8.91,9.693,white)
  for(const s of sides){
    const x=s*4.36
    f.rod(gold,[x,4.28,-18.27],[x,14.41,-16.6],.678)
    f.rod(orange,[x,4.28,-11.41],[x,13.73,-16.41],.367)
    netDrum(f,s*2.139,6.134,-7.416,1.574)
    f.tube(gold,[x,5.942,2.843],[s*6.59,14.817,-10.571],.235)
    f.tube(iron,[0,17.088,2.543],[s*6.59,14.817,-10.571],.077)
    f.box(iron,x,7.14,2.14,1.436,6.05,1.642)
    if(close){
      f.ladder(white,x,4.31,-16.16,9.68,.779)
      f.wire(iron,[x,14.14,-16.7],[s*2.136,7.139,-7.419],.065,.536)
      f.wire(iron,[s*6.59,14.817,-10.571],[x,14.14,-16.7],.051,.883)
      for(let i=0;i<6;i++)f.ball(i%2?white:orange,s*5.912,3.371,-10.58+i*2.463,.579)
      for(let i=0;i<3;i++){
        const z=-3.85+i*1.859
        f.box(ice,s*2.79,4.698,z,2.606,1.38,1.797)
        f.box(navy,s*2.79,5.418,z,2.688,.151,1.834)
      }
      winch(f,s*2.27,5.23,16.56,.92)
    }
  }
  f.box(gold,0,14.31,-16.61,9.45,.69,.662)
  f.pipe(white,0,10.58,2.543,.238,13.67)
  f.box(ice,0,13.571,2.543,9.854,.316,.336)
  f.tube(iron,[0,17.013,2.543],[0,14.331,-16.72],.091)
  return f.geometry()
}

export function catamaran(close=true){
  const f=new Forge()
  f.close=close
  for(const s of sides){
    const first=f.pos.length
    hull(f,38.4,3.868,3.537,white,ice,teal)
    for(let i=first;i<f.pos.length;i+=3)f.pos[i]+=4.091*s
  }
  f.box(navy,0,3.46,-1.904,11.51,.898,30.371)
  for(let k=0;k<2;k++){
    const w=10.67-1.771*k,d=27.53-6.95*k,y=4.284+3.131*k,z=-2.433+1.966*k
    f.box(white,0,y,z,w,1.111,d)
    f.box(glass,0,y+1.433,z,w-.253,1.971,d-.232)
    f.box(white,0,y+2.521,z,w+.356,.525,d+.541)
    for(const s of sides){
      f.box(teal,s*w*.507,y+.206,z,.19,.39,d)
      for(let i=-4;i<=4;i++)f.box(ice,s*(w*.5-.083),y+1.455,z+i*.122*d,.178,2.11,.139,-.176)
      if(close){
        f.rail(white,[s*w*.486,y+2.8,z-d*.487],[s*w*.486,y+2.8,z+d*.487],.87,1.31)
        for(let j=0;j<3;j++)lifering(f,s*w*.511,y+.144,z-8.42+j*8.42,.325)
      }
      f.box(ice,0,y+1.439,z+s*d*.5,.215,2.019,.225)
    }
  }
  mast(f,0,10.174,3.253,4.17)
  f.box(teal,0,10.227,-4.784,6.42,.421,8.432)
  if(close){
    stair(f,0,3.836,-16.59,3.261,5.725)
    for(const s of sides){
      for(let j=0;j<5;j++)f.box(glass,s*1.579,10.463,-7.96+j*1.548,2.918,.136,1.413)
      f.rail(white,[s*3.787,3.86,-16.726],[s*3.787,3.86,-12.961])
      winch(f,s*4.19,4.286,14.78,.54)
      vent(f,s*2.167,10.118,5.684,.846)
    }
  }
  return f.geometry()
}

export function survey(close=true){
  const f=new Forge()
  f.close=close
  hull(f,69.2,16.72,6.229,red,teal,ice)
  f.box(white,0,7.621,8.98,14.463,3.83,24.119)
  cabin(f,12.313,9.47,10.49,15.662,white)
  f.ball(ice,-3.582,17.07,5.467,2.262)
  f.pipe(white,-3.582,15.193,5.467,1.34,2.076)
  f.box(navy,0,12.237,-2.93,6.372,7.13,3.32)
  f.box(orange,0,16.33,-2.93,6.677,1.336,3.478)
  f.box(gold,0,19.146,-32.471,12.35,.92,.91)
  for(const s of sides){
    f.rod(gold,[s*6.63,6.21,-24.834],[s*5.46,19.081,-32.471],.82)
    f.rod(gold,[s*6.63,6.21,-30.62],[s*5.46,19.081,-32.471],.724)
    f.box(teal,s*3.213,7.779,-10.319,5.292,3.748,10.672)
    if(close){
      winch(f,s*5.194,6.08,-19.372,1.432)
      f.wire(wood,[s*5.194,7.56,-19.371],[s*3.823,19.184,-32.486],.084,.511)
      stair(f,s*6.482,6.03,-8.763,3.66,5.764)
      for(let j=0;j<9;j++)f.box(glass,s*7.245,8.122,-1+j*2.478,.148,1.459,1.749)
      f.rail(white,[s*7.093,9.466,-2.824],[s*7.093,9.466,20.762])
      f.ladder(ice,s*2.731,9.36,-4.669,6.82,.78)
      for(let i=0;i<6;i++)f.box(ink,s*3.207,12.071+i*.544,-2.93,.148,.249,2.86)
    }
  }
  f.pipe(orange,0,10.232,-31.117,2.17,1.761)
  f.pipe(iron,0,14.967,-31.789,.056,8.543)
  f.pipe(ice,0,13.587,25.03,.213,11.66)
  f.box(iron,0,17.156,25.03,6.134,.16,.234)
  return f.geometry()
}

// A compact silhouette per class for the far horizon, retaining the
// twin hulls, tilted trawl frames, sail profiles and the container stacks.
export function outline(i,length){
  const f=new Forge()
  const w=[24.6,31.27,6.26,11.08,11.96,11.96,16.72][i]
  const h=[8.61,11.71,2.63,3.39,4.22,3.54,6.23][i]
  const c=[navy,iron,white,navy,teal,white,red][i]
  const beam=i===5?w*.339:w
  for(const x of i===5?[-4.091,4.091]:[0]){
    f.box(c,x,h*.386,-length*.09,beam,h*1.147,length*.798)
    for(const s of sides){
      const a=[x+s*beam*.5,h,.305*length],b=[x,h*1.281,length*.5]
      f.face(c,a,b,[x,-1,length*.466],[a[0],-1,a[2]])
      f.face(ice,a,b,[x,h,a[2]])
    }
  }
  if(i===2){
    f.box(white,0,3.19,0,4.74,2.153,9.16)
    f.face(white,[0,33.59,1.92],[0,5.2,1.92],[2.17,5.2,-11.64])
    f.face(ice,[0,30,1.91],[-2.1,3.73,12.54],[0,3.73,1.92])
  }else{
    const z=[-4,-65,0,3,8,-2,9][i]
    const d=[96,15,0,10,10,26,22][i],rise=[14,17,0,8,5,6,8][i]
    f.box(i===3?orange:white,0,h+rise*.47,z,w*.841,rise,d)
    f.box(navy,0,h+rise*.76,z,w*.852,rise*.221,d+.181)
    if(i===0){
      f.box(navy,0,27,-16,14,11,10,-.23)
      f.box(white,0,25,28,23,7,16)
    }
    if(i===1)for(let j=0;j<8;j++)f.box([red,teal,navy,gold][j%4],0,16.7,j*13.75-47.16,26.7,11.91,13.42)
    if(i===4||i===6)for(const s of sides)
      f.rod(gold,[s*w*.42,h,-length*.34],[s*w*.36,h+11,-length*.45],.77)
  }
  return f.geometry()
}
