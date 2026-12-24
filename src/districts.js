import {F,fabric} from './urbanMaterial.js'
import {skyline,pearl,sand,stone,steel,metal,ink,gold,blue,aqua,pool,oxide,copper,green,wood,red} from './urbanSkyline.js'

const sides=[-1,1],tau=Math.PI*2
const asphalt=[.139,.162,.181],paved=[.421,.449,.445],tile=[.568,.538,.484]
const glass=[aqua,blue,[.17,.286,.337],[.18,.386,.45],[.214,.372,.414],[.257,.255,.214]]
const home=[pearl,sand,stone,[.74,.682,.57],[.627,.551,.476],[.752,.756,.733]]
const masonry=[[.593,.34,.223],[.553,.248,.172],[.695,.44,.304],sand,[.479,.347,.303]]
const cars=[pearl,stone,steel,blue,oxide,gold,pearl,red,ink,aqua]
const gardens=[[.207,.386,.149],[.126,.285,.137],[.205,.323,.153],green]
const pick=(r,items)=>items[Math.floor(r()*items.length)]

// Coordinates here are lot indices. These anchor the skyline, leaving the
// lower southern waterfront open to the player arriving from the bay.
const anchors=new Map([
  ['4/13','beacon'],['6/13','gateway'],['3/11','sail'],['9/12','observation'],
  ['6/10','spiral'],['3/14','wheel'],['4/16','stadium']
])
function publicWorks({add:b,fine:s,blocks,urban}){
  function vehicle(x,y,z,r,across,sign){
    const bus=r()<.081,col=bus?(r()>.5?gold:aqua):pick(r,cars)
    const len=bus?10.2:3.86+r()*.89,w=bus?2.52:1.88
    function part(dx,dy,dz,a,h,d,c,mode=0){
      if(across)s(x+sign*dz,y+dy,z-sign*dx,d,h,a,c,mode)
      else s(x+sign*dx,y+dy,z+sign*dz,a,h,d,c,mode)
    }
    part(0,.193,0,w+.08,.341,len+.28,ink)
    part(0,.663,0,w,bus?1.35:.87,len,col)
    part(0,bus?1.98:1.29,bus?0:-.18,w-.15,bus?1.39:.76,len*(bus?.97:.65),ink)
    part(0,bus?2.71:1.716,bus?0:-.21,w-.09,.16,len*(bus?.99:.484),col)
    if(bus)part(0,3.04,-1.7,1.43,.61,3.39,stone)
    for(const k of sides){
      part(k*w*.349,.75,len*.5,.35,.243,.121,pearl,F.lamp)
      part(k*w*.349,.7,-len*.5,.32,.25,.147,red,F.lamp)
    }
  }
  function streets(x,h,z,r,canal,i){
    b(x,h+.125,z,144,.25,140,asphalt,F.road)
    if(!canal)b(x,h+.44,z,130,.449,126,pick(r,[paved,tile,paved,stone]),F.paver)
    for(const sign of sides){
      // One lane each side in both directions. Each block owns its two
      // half-streets, so no coincident crossroads or duplicated cars.
      for(let l=-2;l<=2;l++){
        const bridge=canal&&Math.abs(l)<=1&&(sign<0?i>2:i<11)
        if(r()<.4)vehicle(x+sign*69.42,h+(bridge?.845:.25),z+l*21+r()*5,r,false,sign)
        if(r()<.42)vehicle(x+l*21+r()*5,h+.25,z+sign*67.53,r,true,-sign)
      }
      for(let l=-48;l<=48;l+=16){
        if((!canal||Math.abs(l)>26)&&r()<.79)urban.push(x+sign*60,h+.64,z+l,9+r()*8)
        if(r()<.72)urban.push(x+l,h+.64,z+sign*58,8+r()*9)
      }
      for(const j of sides){
        const xx=x+sign*63.1,zz=z+j*53
        s(xx,h+4.51,zz,.286,8.6,.286,metal)
        s(xx+sign*1.4,h+8.85,zz,3.14,.33,.43,steel)
        s(xx+sign*2.65,h+8.62,zz,1.46,.35,.68,[1,.816,.459],F.lamp)
        s(xx,h+4.81,zz,.41,1.64,1.37,j===1?oxide:aqua)
      }
    }
  }

  function canal(x,h,z,i,r){
    const bank=i===2||i===11?9:0
    const center=x+(i===2?bank*.5:i===11?-bank*.5:0)
    b(center,h+.382,z,144-bank,.242,44,pool,F.water)
    if(bank)b(x+(i===2?-60:60),h+.472,z,10,.59,44,sand,F.paver)
    for(const k of sides){
      b(x,h+.472,z+k*42.5,130,.57,41,paved,F.paver)
      b(x,h+.857,z+k*43.5,117,.341,23,pick(r,gardens),F.lawn)
      b(x,h+.8,z+k*22.4,130,.76,1.29,sand)
      for(let j=-4;j<=4;j++){
        urban.push(x+13.1*j,h+1,z+k*(42+r()*6),12+r()*9)
        s(x+12*j,h+1.21,z+k*28,3.7,.86,1.25,wood)
        s(x+12*j,h+1.76,z+k*28.5,3.7,.82,.17,wood)
      }
      if(i!==2){
        b(x-72,h+.54,z,15,.61,52,asphalt)
        b(x-72+k*7.5,h+1.16,z,1.11,1.65,49,stone)
        for(let j=-2;j<=2;j++)s(x-72+k*7.5,h+2.48,z+j*9,1.37,1.52,1.24,sand)
      }
    }
    // Foreshortened hull, cabin, mast and small timber landing.
    if(r()>.21){
      const u=x+Math.round(r()*64-32),k=r()<.5?-1:1
      b(u,h+1.01,z+15*k,3.8,.84,15,wood)
      b(u-5.5,h+1.05,z+10*k,5.4,1.46,15,pearl,0,'flare')
      b(u-5.5,h+2.41,z+10.73*k,3.44,1.37,7.71,blue,F.glass)
      b(u-5.5,h+3.19,z+10.73*k,4.01,.34,8.11,pearl)
      b(u-5.5,h+5.03,z+10.73*k,.245,4.29,.245,metal)
    }
  }
  function park(x,y,z,r){
    const type=r()
    b(x,y+.081,z,112,.16,109,pick(r,gardens),F.lawn)
    for(const k of sides){
      b(x,y+.212,z,4.8,.126,151,sand,0,'box',k*.797)
      for(let j=-3;j<=3;j++){
        b(x+j*15,y+.61,z+k*52,9,.89,2.17,[.117,.283,.096])
        s(x+k*52,y+.733,z+14.5*j,2.67,1.19,7.38,[.106,.234,.134])
      }
    }
    for(let j=0;j<86;j++){
      const u=r()*100-50,v=r()*97-48
      if(Math.hypot(u,v)>31&&Math.abs(Math.abs(u)-Math.abs(v))>6)
        urban.push(x+u,y+.11,z+v,10+r()*15)
    }
    b(x,y+.355,z,61,.27,61,sand,F.paver,'drum')
    if(type<.46){
      b(x,y+.816,z,51,1.06,51,stone,0,'drum')
      b(x,y+1.38,z,48,.26,48,pool,F.water,'drum')
      for(let j=0;j<3;j++){
        const yy=y+2+j*2.41
        b(x,yy,z,3.38,4.27,3.38,sand,0,'tank')
        b(x,yy+1.27,z,14-3*j,1.36,14-3*j,pearl,0,'flare')
      }
    }else if(type<.74){
      for(let j=0;j<3;j++){
        const a=j*tau/3
        b(x+Math.sin(a)*5,y+15,z+Math.cos(a)*5,32,32,32,j===0?gold:oxide,0,'rim',a,.14,Math.PI*.159)
      }
      blocks.push([x,z,17,17,y+32])
    }else{
      b(x,y+1.12,z,40,1.77,40,paved,0,'drum')
      for(let j=0;j<12;j++){
        const a=j*tau/12
        b(x+15*Math.sin(a),y+9,z+15*Math.cos(a),1.81,15,1.81,pearl,0,'tank')
      }
      b(x,y+17,z,36,2.19,36,sand,0,'drum')
      b(x,y+18,z,33,22,33,aqua,0,'dome')
      blocks.push([x,z,18,18,y+29])
    }
  }
  function industry(x,y,z,r){
    const trim=pick(r,[oxide,aqua,metal])
    b(x-18,y+7,z-12,72,14,78,stone,F.vent)
    blocks.push([x-18,z-12,36,39,y+20])
    for(let j=-2;j<=2;j++){
      const u=x-18+j*14.4
      b(u,y+16.36,z-12,15.26,1.12,79,pearl,F.shingle,'box',0,.328)
      b(u+6.88,y+16.16,z-12,.91,4.36,77,blue,F.glass)
      b(u,y+10,z+27.15,12,5.18,.61,trim,F.vent)
    }
    for(let j=-1;j<=1;j++){
      const v=z-10+27*j
      b(x+37,y+12,v,22,24,22,pearl,F.vent,'drum')
      b(x+37,y+18,v,22.26,2.72,22.26,trim,0,'drum')
      b(x+37,y+24,v,22,4.98,22,stone,0,'cone')
      b(x+37,y+26.65,v,4,.75,4,steel,0,'tank')
      blocks.push([x+37,v,11,11,y+27])
    }
    b(x-7,y+.112,z+43,84,.192,10,asphalt,F.parking)
    for(let j=-12;j<=12;j++)if(r()<.58)vehicle(x-7+j*3+1.5,y+.213,z+43,r,false,1)
    for(let j=0;j<2;j++){
      const u=x-45+j*18
      s(u,y+1.87,z+30,11.54,3.72,3.35,j?oxide:aqua,F.vent)
      s(u-7.2,y+1.6,z+30,3.07,3.2,3.23,pearl)
    }
  }
  return {streets,canal,park,industry}
}

export function buildCity(scene,lightSource,_material,blocks,ground,random){
  const urban=[]
  const parts={...fabric(scene,lightSource),blocks,urban}
  const towers=skyline(parts),civic=publicWorks(parts)
  const b=parts.add
  for(let i=0;i<16;i++)for(let j=0;j<25;j++){
    const x=1450+144*i,z=-4640+140*j
    if(Math.hypot((x-2530)/1600,(z+3000)/2420)>.738)continue
    // Independent streams keep a change to a single lot from reshuffling
    // every other neighbourhood or changing the street trees.
    const index=1+i*25+j,r=random((index*2654435761)>>>0)
    const h=ground(x,z),y=h+.664,canal=j===15&&i>=2&&i<=11
    civic.streets(x,h,z,random((index*155111263)>>>0),canal,i)
    if(canal){civic.canal(x,h,z,i,r);continue}
    const anchor=anchors.get(i+'/'+j)
    if(anchor){towers[anchor](x,y,z);continue}
    if(r()<.088||(j===14&&i===4)||(i===8&&j===12)){
      civic.park(x,y,z,r);continue
    }
    if((i>=13&&j<14||j<=2)&&r()<.74){
      civic.industry(x,y,z,r);continue
    }
    const core=Math.exp(-((x-2226)**2+(z+3010)**2)/386000)
    const east=Math.exp(-((x-3080)**2+(z+3480)**2)/226000)
    const density=Math.max(core,.79*east)
    const district=r()
    if((j>=19||i<3||i>=13)&&district<.659){
      // Terraced neighbourhoods with shared interior courtyards, slate
      // and terracotta pitched roofs and individual shop fronts.
      const n=r()>.34?3:2
      for(const k of sides){
        const rise=14+Math.floor(r()*4)*3.51
        for(let l=0;l<n;l++){
          const xx=x+(l-(n-1)*.5)*106/n
          towers.building(xx,y,z+k*33,106/n-3-r()*5,26+r()*11,rise+r()*3.1,2,pick(r,masonry),r)
        }
      }
      b(x,y+.093,z,105,.176,18,pick(r,gardens),F.lawn)
      for(let k=-4;k<=4;k++)urban.push(x+k*11,y+.16,z+r()*5,10+r()*8)
      continue
    }
    let plots
    if(district<.19){
      plots=[[-27,-11,43,73],[27,16,41,70]]
      b(x+27,y+.082,z-37,44,.163,23,green,F.lawn)
      b(x-27,y+.078,z+41,47,.151,16,green,F.lawn)
    }else if(district<.42){
      plots=[[-29,-29,42,39],[29,-29,41,42],[-29,29,39,41],[29,29,42,39]]
    }else if(district<.78){
      const dir=r()>.5?1:-1
      plots=[[-dir*28,0,45,76],[dir*29,-28,39,39],[dir*29,28,43,41]]
    }else{
      plots=[[0,-29,83,41],[-29,27,43,42],[27,27,39,41]]
    }
    plots.forEach(([u,v,w,d],lot)=>{
      const height=18+Math.round(10*r()+density*(13+35*r())*(lot===0?1:.71))*3.85
      const family=r()
      const style=height>66?(family<.34?0:family<.46?1:family<.66?3:family<.81?4:5):
        (family<.41?1:family<.68?2:family<.81?3:family<.92?0:5)
      const cladding=style===2?masonry:style===1||style===3?home:glass
      towers.building(x+u,y,z+v,w+r()*6-5,d+r()*5-4,height,style,pick(r,cladding),r)
    })
  }
  return {...parts.finish(),urban}
}
