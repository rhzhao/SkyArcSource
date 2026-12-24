import {Forge,sides,tau,white,ice,grey,iron,ink,gold,orange,red,glass,light,teal} from './offshoreKit.js'
import {winch,lifering,vent} from './offshoreDeck.js'

const polar=(r,y,a)=>[r*Math.sin(a),y,r*Math.cos(a)]
export function serviceDeck(f){
  // Bolted tower sections and their lower flange, inspectable from below.
  for(const y of [20,46,74,102,123]){
    const r=5.39-(y-20)*.02165
    f.torus(grey,0,y-.17,0,r,.065,Math.PI/2)
    f.torus(ice,0,y+.17,0,r,.096,Math.PI/2)
    for(let j=0;j<32;j++){
      const a=j*tau/32
      f.pipe(grey,...polar(r+.052,y+.164,a),.072,.338)
    }
  }
  for(let j=0;j<18;j++){
    const a=tau*j/18,b=tau*(j+1)/18
    f.rod(gold,polar(7.86,16.51,a),polar(7.86,16.51,b),.198,.115)
    f.rod(ice,polar(5.46,16.462,a),polar(7.757,16.462,a),.054)
    f.tube(iron,polar(6.12,10.964,a),polar(7.79,15.862,a),.127)
    f.tube(gold,polar(6.12,11.01,a),polar(7.58,15.699,b),.121)
    f.rod(ink,polar(6.21,4.12,a),polar(6.21,4.12,b),.392,.098)
    if(j%3===0){
      f.pipe(grey,...polar(7.75,18.22,a),.161,.458)
      f.ball(light,...polar(7.75,18.527,a),.183)
    }
  }
  // Transverse steel strips across the maintenance grating. Keep a
  // continuous inner rim at the base of the tower and a toe board outside.
  for(let i=0;i<108;i++){
    const a=tau*i/108
    const r=6.616
    f.box(grey,...polar(r,16.455,a),.048,.069,2.416,0,a)
    if(!(i%3)){
      f.pipe(iron,...polar(5.432,16.573,a),.094,.176)
      f.pipe(ice,...polar(7.642,16.552,a),.092,.164)
    }
  }
  for(const s of sides){
    for(let i=0;i<4;i++){
      const z=-8.965+i*3.188
      f.rod(ice,[s*4.317,128.533,z],[s*4.317,130.747,z],.106)
      f.tube(iron,[s*4.381,130.129,z-.587],[s*4.381,130.129,z+.587],.084)
    }
    // Flanged inspection ports, individual retaining bolts and handles.
    for(let j=0;j<2;j++){
      const z=-2.383+j*3.523
      f.torus(grey,s*4.336,129.169,z,.794,.081,0,Math.PI/2)
      f.pipe(ice,s*4.334,129.169,z,.703,.194,0,Math.PI/2)
      f.box(iron,s*4.438,129.032,z,.17,.671,.101)
      for(let i=0;i<10;i++){
        const a=i*tau/10
        f.pipe(iron,s*4.427,129.169+.614*Math.cos(a),z+.614*Math.sin(a),.043,.121,0,Math.PI/2)
      }
    }
    // Inspection ladder to the machine-room roof, with safety hoops.
    for(let j=0;j<5;j++){
      const y=127.33+j*1.053
      f.torus(ice,s*2.931,y,-11.387,.533,.033,Math.PI/2)
    }
    for(const x of [-.461,.461])f.pipe(ice,s*2.931+x,129.397,-11.661,.047,5.778)
  }
  f.ladder(white,-2.93,125.189,-11.137,7.49,.89)
  for(const y of [3.869,7.483,10.921,13.78])f.torus(gold,0,y,0,6.21-.024*y,.094,Math.PI/2)
  for(const s of sides){
    f.rail(gold,[s*.81,16.45,5.75],[s*.81,16.45,8.41],1.681,.804,.071)
    for(let j=0;j<5;j++){
      f.rod(iron,[s*1.28,1.83+j*3.29,5.614],[s*1.28,1.83+j*3.29,7.78],.312)
      f.torus(grey,s*1.28,2.17+j*3.29,7.82,.314,.051,Math.PI/2)
    }
    lifering(f,s*7.943,17.131,0,.541)
    f.box(teal,s*1.976,18.102,5.167,.93,3.172,.785)
    for(let i=0;i<9;i++)f.box(iron,s*1.976,17.267+i*.175,5.571,.718,.076,.115)
    f.wire(ink,[s*1.93,19.37,5.253],[s*1.17,20.63,5.252],.065,.164)
    f.rail(ice,[s*3.97,131.83,-10.376],[s*3.97,131.83,4.298],1.114,1.486)
    f.rail(ice,[-3.93,131.83,s<0?-10.37:4.269],[3.93,131.83,s<0?-10.37:4.269],1.12,1.23)
    for(let i=0;i<5;i++){
      const z=-9.92+i*3.329
      f.box(ice,4.307*s,128.53,z,.132,5.58,.128)
      for(let n=0;n<4;n++)f.box(grey,4.376*s,125.87+n*1.706,z,.12,.104,.143)
    }
    for(let i=0;i<2;i++)vent(f,s*1.459,132.673,-4.624+i*2.862,1.234)
    f.pipe(ice,s*2.872,133.283,2.684,.132,3.041)
    f.tube(iron,[s*2.872,134.806,2.684],[s*2.872,134.806,3.918],.068)
    f.ball(gold,s*2.872,134.807,3.936,.174)
  }
  f.ladder(white,2.93,125.189,-11.137,7.49,.89)
  for(let i=0;i<16;i++)f.box(iron,-1.133,125.82+i*.292,-11.018,4.166,.098,.163)
  f.pipe(glass,0,19.14,5.6,.448,.201,Math.PI/2)
  f.torus(grey,0,19.14,5.72,.449,.066)
  f.box(ink,0,20.931,5.749,1.82,.29,.039)
  f.box(light,0,20.913,5.785,1.597,.152,.069)
}

// Each park has distinct servicing infrastructure. Cargo winches, lower
// inspection galleries, or a tapered lattice with diagonal bracing.
export function stationStyle(style){
  const f=new Forge()
  if(style===0){
    for(const s of sides){
      const x=s*5.864
      winch(f,x,16.462,2.547,.858)
      f.pipe(gold,x,18.821,1.06,.217,4.813)
      f.tube(gold,[x,20.42,1.06],[x,21.986,5.477],.146)
      f.tube(iron,[x,21.219,1.06],[x,22.036,5.477],.047)
      f.tube(iron,[x,22,5.477],[x,18.561,5.477],.058)
      f.ball(orange,x,18.531,5.477,.328)
    }
  }else if(style===1){
    f.pipe(grey,0,7.68,0,7.993,.336)
    for(let i=0;i<20;i++){
      const a=i*tau/20,b=(i+1)*tau/20
      f.rail(orange,polar(7.77,7.841,a),polar(7.77,7.841,b))
      f.tube(iron,polar(6.136,4.589,a),polar(7.816,7.493,a),.118)
    }
  }else{
    for(let i=0;i<8;i++){
      const a=tau*i/8,b=tau*(i+1)/8
      f.tube(orange,polar(8.12,-2,a),polar(7.77,15.864,a),.274)
      for(let j=0;j<3;j++){
        f.tube(ice,polar(7.88,j*5,a),polar(7.88,5+j*5,b),.149)
        f.tube(ice,polar(7.88,j*5,b),polar(7.88,5+j*5,a),.149)
      }
    }
  }
  return f.geometry()
}

export function hubGear(f){
  f.torus(grey,0,0,-.71,3.838,.109)
  f.torus(ice,0,0,2.71,3.648,.081)
  for(let i=0;i<3;i++){
    const a=i*tau/3,c=Math.cos(a),s=Math.sin(a)
    for(const d of [3.949,4.383,4.728]){
      const begin=f.pos.length
      f.torus(d===4.383?iron:ice,-s*d,c*d,.047,1.69,.133,Math.PI/2,0)
      // Align each circular coupling normal to its blade axis.
      const end=f.pos.length
      for(let j=begin;j<end;j+=3){
        const x=f.pos[j]+s*d,y=f.pos[j+1]-c*d
        f.pos[j]=c*x-s*y-s*d;f.pos[j+1]=s*x+c*y+c*d
        const u=f.norm[j],v=f.norm[j+1]
        f.norm[j]=c*u-s*v;f.norm[j+1]=s*u+c*v
      }
    }
  }
  for(let i=0;i<24;i++){
    const a=i*tau/24
    f.pipe(grey,Math.sin(a)*3.696,Math.cos(a)*3.696,-.849,.084,.234,Math.PI/2)
  }
}
