import {faceDetail} from './urbanDetail.js'
import {F} from './urbanMaterial.js'

export const pearl=[.868,.875,.823],sand=[.69,.604,.47],stone=[.57,.599,.617],
  steel=[.266,.326,.369],metal=[.14,.195,.219],ink=[.047,.071,.092],gold=[.945,.542,.112],
  blue=[.112,.338,.469],aqua=[.067,.362,.383],pool=[.029,.368,.446],oxide=[.599,.199,.092],
  copper=[.553,.318,.181],green=[.156,.336,.157],wood=[.447,.313,.172],red=[.89,.085,.035]
export const styles=['Curtain office','Balcony hotel','Brick loft','Deco tower','Round residence','Glass pavilion',
  'Garden terraces','Twin lanterns','Timber exchange','Vaulted market','Copper lantern','Diagrid office']
const sides=[-1,1],tau=2*Math.PI
export function skyline({add:b,fine:s,fitting:fit,closeup:close,beam,blocks,styleCounts}){
  function roundHit(x,z,w,d,top,bottom=0){
    for(let j=-2;j<=2;j++)
      blocks.push([x,z+j*d*.2,w*.5*Math.sqrt(1-(j*.4)**2),d*.1,top,bottom])
  }
  function mast(x,y,z,h){
    b(x,y+h*.175,z,1.9,.35*h,1.9,steel,F.plain,'tank')
    for(let j=0;j<6;j++)
      b(x,y+h*(.35+.10833*(j+.5)),z,.94,.109*h,.94,j%2?oxide:pearl)
    b(x,y+h+.41,z,1.22,.95,1.22,red,F.lamp)
    blocks.push([x,z,1,1,y+h+.95])
  }
  function roof(x,y,z,w,d,r,hotel){
    const curb=r()>.5?stone:sand
    for(const k of sides){
      s(x,y+.56,z+k*(d*.5-.28),w,1.12,.52,curb)
      s(x+k*(w*.5-.28),y+.57,z,.53,1.14,d-.99,curb)
    }
    const plant=x-w*.307
    close(x-w*.13,y+1.15,z-d*.238,Math.min(4,w*.138),2.312,d*.215,stone,0,'plantRoom')
    b(plant,y+1.65,z,Math.min(8,w*.27),3.3,d*.62,steel,F.vent)
    for(let j=-1;j<=1;j++){
      s(plant,y+3.52,z+j*d*.194,4,.49,4,stone,0,'tank')
      s(plant,y+3.81,z+j*d*.194,3.35,.15,3.35,ink,F.fan,'tank')
      fit(plant,y+4.02,z+j*d*.194,3.34,.47,3.34,stone,0,'impeller',j*.46)
    }
    // The service aisle, condensate pipe and access rails do not depend
    // on the roof furnishing choice or consume the parcel generator's RNG.
    fit(x-w*.182,y+.62,z+d*.267,w*.24,.77,d*.127,metal,0,'pipeRack')
    s(plant-w*.069,y+4.23,z+d*.26,.28,1.65,.28,metal,0,'tank')
    s(plant-w*.069,y+5.03,z+d*.26,.469,.248,.469,steel,0,'tank')
    close(x+w*.233,y+1.57,z+d*.48,w*.38,.937,.22,pearl,0,'baluster')
    const panel=r()
    if(panel<.25&&w>34&&d>33&&y>91){
      b(x+w*.118,y+.51,z,19,1.03,19,[.135,.256,.237],F.landing,'drum')
      for(const a of sides)for(const c of sides)s(x+w*.118+a*7,y+1.3,z+c*7,.52,.68,.52,gold,F.lamp)
    }else if(hotel&&panel>.68){
      b(x+w*.135,y+.42,z,w*.493,.81,d*.712,sand,F.paver)
      b(x+w*.135,y+.85,z,w*.359,.183,d*.571,pool,F.water)
      for(let i=-2;i<=2;i++)s(x+w*.346,y+1.12,z+d*i*.109,w*.049,.68,d*.071,pearl)
    }else if(panel<.58){
      b(x+w*.159,y+.42,z,w*.493,.77,d*.713,green,F.lawn)
      s(x+w*.15,y+.88,z,w*.115,.23,d*.713,sand)
      for(let n=-1;n<=1;n++){
        fit(x+w*.30,y+1.8,z+d*n*.14,w*.129,1.9+Number(n===0),d*.134,[.165,.321,.119],0,'dome')
        fit(x-w*.04,y+1.68,z+d*.15*n,w*.113,1.67,d*.125,[.314,.45,.164],0,'dome')
      }
      for(const a of sides){
        s(x+w*.158,y+.92,z+a*d*.19,w*.494,.29,d*.067,sand)
        for(const v of sides)s(x+w*(.156+.168*v),y+1.33,z+a*d*.071,w*.14,1.57,d*.12,[.108,.253,.137])
      }
    }else{
      for(let k=0;k<3;k++)
        s(x+w*.146,y+1.12,z+(k-1)*d*.234,w*.487,.32,d*.2,[.038,.133,.212],F.solar,'box',0,0,.19)
      s(x+w*.398,y+.31,z,.48,.61,d*.66,steel)
    }
    if(y>75&&r()<.4)mast(x-w*.314,y+3.3,z-d*.22,5+r()*10)
  }

  // Work in facade coordinates. Set each bay back from the corner frames.
  // Depth projects outwards, so returns and reveals also face the street on
  // the north and west sides. The same pitch as the window shader aligns
  // the projecting fins with real groups of windows.
  function frontage(x,y,z,w,d,h,style,attached){
    const brick=style===2,hotel=style===1,deco=style===3
    const tone=deco?sand:brick?pearl:hotel?stone:style===5?metal:stone
    const pitch=brick?4.25:hotel?3.15:style===0?2.45:3.78
    const height=h-5.7
    for(const k of sides)for(let axis=0;axis<2;axis++){
      const width=axis?d:w,depth=axis?w:d
      const dir=axis?k*Math.PI*.5:k===1?0:Math.PI
      const side=(u,level,v,a,rise,c,col,kind)=>{
        const xx=x+(axis?k*(depth*.5+v):u)
        const zz=z+(axis?u:k*(depth*.5+v))
        fit(xx,level,zz,a,rise,c,col,0,kind,dir)
      }
      if(axis===0&&k===attached){
        const columns=Math.max(3,Math.round(width/(brick?6.3:7.9)))
        const spread=(width-3.1)/columns
        const awning=brick?2.36:3.1
        s(x,y+4.88,z+k*(depth*.5+awning*.47),width-.93,.45,awning+1,brick?copper:tone)
        s(x,y+4.572,z+k*(depth*.5+awning+.28),width-.81,.213,.251,brick?sand:metal)
        for(let i=0;i<=columns;i++){
          const u=spread*(i-columns*.5)
          side(u,y+2.34,awning-.51,brick?1.11:1.33,4.68,brick?1.11:1.33,brick?sand:pearl,'arcade')
        }
      }
      if(hotel||brick){
        // Preserve the deep stepped balconies and use paired stone piers
        // on loft end walls, tying the cornice back to the shopfront below.
        if(brick&&axis&&width>24){
          for(const u of sides)side(u*(width*.5-2.4),y+5.7+height*.5,.273,1.06,height,.76,tone,'pilaster')
        }
        if(hotel&&axis===0&&k!==attached)
          for(const u of sides)side(u*w*.24,y+5.7+height*.5,.308,1.56,height,1.06,tone,'pilaster')
        continue
      }
      const bays=Math.max(2,Math.round(width/pitch))
      const spacing=width/bays
      const step=deco?3:2
      for(let j=1;j<bays;j+=step){
        const u=spacing*(j-bays*.5)
        if(axis&&!deco&&Math.abs(u)<d*.119)continue
        if(!axis&&deco&&Math.abs(Math.abs(u)-w*.23)<1.71)continue
        if(deco)side(u,y+5.7+height*.5,.51,1.18,height,1.44,pearl,'pilaster')
        else side(u,y+5.7+height*.5,.458,.714,height,1.22,tone,'mullion')
      }
    }
  }
  // Buildings in the newer quarters use separate footprints for every
  // set-back. Split towers preserve an actual gap above the shared podium.
  function signature(x,y,z,w,d,h,style,color,r){
    function mass(u,v,width,depth,base,height,mat,mode){
      b(u,base+height*.5,v,width,height,depth,mat,mode)
      b(u,base+height,v,width+.79,.87,depth+.79,stone,F.slate)
      faceDetail(close,u,base,v,width,depth,height,mode,mat)
      blocks.push([u,v,width*.5,depth*.5,base+height+.56,base])
    }
    const top=y+h
    if(style===6){
      const count=h>65?4:3
      for(let j=0;j<count;j++){
        const depth=d*(1-.155*j),width=w*(1-.062*j),level=y+h*j/count,zz=z-(d-depth)*.39
        mass(x,zz,width,depth,level,h/count,pearl,F.ribbon)
        const border=zz+depth*.5
        b(x,level+h/count+.71,border-d*.073,width*.9,.52,d*.115,green,F.lawn)
        for(let k=-3;k<=3;k++){
          s(x+k*width*.107,level+h/count+1.53,border-d*.072,width*.071,1.58,d*.068,k%2?green:[.108,.263,.117])
        }
        b(x,level+h/count+.26,border+.174,width+1.46,1.29,1.117,sand)
      }
      b(x,top+1.78,z-d*.243,w*.419,3.51,d*.173,steel,F.vent)
      return
    }
    if(style===7){
      const podium=Math.min(h*.27,16.6)
      mass(x,z,w,d,y,podium,metal,F.glass)
      for(const k of sides){
        const xx=x+k*w*.268,width=w*.393,rise=(h-podium)*(k<0?.749:1)
        mass(xx,z,width,d*.847,y+podium,rise,k<0?blue:aqua,F.curtain)
        const cap=y+podium+rise
        b(xx,cap+2.74,z,width*.8,5.47,d*.718,steel,F.glass)
        b(xx,cap+5.65,z,width*.89,.624,d*.756,copper)
        for(const j of sides)b(xx+j*width*.468,y+podium+rise*.5,z,1.11,rise+2.43,d*.163,pearl)
        blocks.push([xx,z,width*.45,d*.38,cap+6,cap])
      }
      return
    }
    if(style===8){
      // Limewash, crossed timber infill and a steep slate roof with a
      // pair of chimney stacks. Ridge direction follows the longer wall.
      mass(x,z,w,d,y,h*.81,sand,F.brick)
      const level=y+h*.81,rise=Math.min(9.7,w*.226),angle=Math.atan(2*rise/w)
      b(x,level+rise*.5,z,w,rise,d,pearl,0,'gable')
      for(const k of sides){
        b(x+k*w*.25,level+rise*.5+.18,z,(w*.5+1.48)/Math.cos(angle),.885,d+2.09,metal,F.shingle,'box',0,-angle*k)
        const v=z+k*d*.5
        for(let j=-2;j<=2;j++)b(x+w*.215*j,y+h*.405,v,.479,h*.81,.702,wood)
        for(const side of sides)beam(x+side*w*.411,level+.34,v,x,level+rise,v,.645,wood)
        b(x,level,v,w+.72,.992,.782,wood)
        b(x+k*w*.243,level+rise*.79,z+k*d*.29,1.871,rise*.836,1.753,copper)
        b(x+k*w*.243,level+rise*1.235,z+k*d*.29,2.215,.445,2.18,stone)
      }
      b(x,level+rise+.375,z,.852,.89,d+2.35,oxide)
      blocks.push([x,z,w*.45,d*.5,level+rise+.7,level])
      return
    }
    if(style===9){
      const height=h*.71,level=y+height,rise=Math.min(11,w*.181)
      mass(x,z,w,d,y,height,copper,F.brick)
      for(const k of sides){
        const xx=x+k*w*.243
        b(xx,level,z,w*.484,2*rise,d,blue,F.glass,'vault')
        for(let j=-4;j<=4;j++)b(xx,level,z+j*d*.122,w*.494,2*rise+1.21,.53,pearl,0,'vault')
        b(x,level+.71,z+k*d*.511,w+.7,1.42,1.575,pearl)
      }
      blocks.push([x,z,w*.5,d*.5,level+rise,level])
      return
    }
    if(style===10){
      b(x,y+h*.425,z,w,h*.85,d,copper,F.deco,'octagon')
      for(let j=0;j<8;j++){
        const a=j*tau/8,xx=x+w*.494*Math.sin(a),zz=z+d*.494*Math.cos(a)
        b(xx,y+h*.434,zz,1.26,h*.87,1.31,sand,0,'box',a)
      }
      b(x,y+h*.85,z,w+2,2,d+2,sand,0,'octagon')
      b(x,y+h*.906,z,w*.783,h*.106,d*.783,aqua,F.curtain,'octagon')
      b(x,y+h*.976,z,w*.832,h*.061,d*.832,copper,0,'taper')
      b(x,top+.34,z,w*.571,1.14,d*.571,metal,F.slate,'octagon')
      roundHit(x,z,w,d,top+.9)
      if(h>71)mast(x,top+.91,z,12)
      return
    }
    // Paired load paths form a diamond lattice on the glass envelope.
    mass(x,z,w,d,y,h,blue,F.curtain)
    const levels=Math.max(2,Math.round(h/26))
    for(let j=0;j<levels;j++)for(const k of sides){
      const base=y+h*j/levels,t=base+h/levels,v=z+k*d*.517
      for(const side of sides){
        beam(x+side*w*.456,base,v,x-side*w*.456,t,v,1.215,pearl)
        beam(x+k*w*.515,base,z+side*d*.458,x+k*w*.515,t,z-side*d*.458,.917,steel)
      }
      b(x,(base+t)*.5,v,2.74,2.74,1.97,oxide)
    }
    roof(x,top+.53,z,w,d,r,false)
  }
  // District office buildings, apartment terraces and masonry lofts. The
  // structural bays are full-height components. Near tiles carry recessed
  // balconies, shop canopies, rooftop plant and louvres.
  function building(x,y,z,w,d,h,style,color,r){
    styleCounts[style]++
    if(style>=6)return signature(x,y,z,w,d,h,style,color,r)
    const top=y+h,round=style===4,hotel=style===1,brick=style===2
    const mode=[F.curtain,F.ribbon,F.brick,F.deco,F.curtain,F.glass][style]
    const shape=round?'drum':'box'
    if(round)roundHit(x,z,w,d,top+1)
    else blocks.push([x,z,w*.5,d*.5,top+1])
    b(x,y+2.68,z,w-1,5.36,d-1,metal,F.glass,shape)
    b(x,y+5.4,z,w+1.1,.88,d+1.1,brick?sand:pearl,F.plain,shape)
    b(x,y+(h+5.7)*.5,z,w,h-5.7,d,color,mode,shape)
    if(!round)faceDetail(close,x,y+5.7,z,w,d,h-5.7,mode,color)
    const membrane=round?pearl:brick?metal:hotel?stone:h>96?steel:[.403,.416,.408]
    b(x,top+.45,z,w+1,.9,d+1,membrane,F.slate,shape)
    if(round){
      for(let i=0;i<20;i++){
        const a=i*tau/20,xx=x+Math.sin(a)*(w*.5+.32),zz=z+Math.cos(a)*(d*.5+.32)
        fit(xx,y+(h+5.7)*.5,zz,.73,h-5.7,1.03,i%5?stone:pearl,0,'mullion',a)
        if(i%2===0)fit(xx,y+2.49,zz,1.65,4.98,1.65,stone,0,'arcade')
      }
      for(let i=17;i<h-2;i+=19)b(x,y+i,z,w+1.45,1.16,d+1.45,pearl,F.plain,'drum')
      b(x,top+2.94,z,w*.564,4.08,d*.564,stone,F.vent,'tank')
      b(x,top+5.16,z,w*.493,.54,d*.493,metal,F.slate,'tank')
      if(h>120)mast(x,top+5.5,z,18)
      return
    }
    const trim=style===3?copper:hotel?pearl:brick?sand:steel
    const attached=r()>.52?1:-1
    frontage(x,y,z,w,d,h,style,attached)
    // A recessed two-leaf vestibule under the arcade. Low shop buildings
    // carry a sloping fabric canopy, while offices have a projecting metal
    // marquee and a warm strip over the door.
    const walnut=[.388,.245,.153]
    const brand=brick?(r()<.5?aqua:oxide):trim
    const entry=(dx,up,out,width,rise,depth,c,mode=0,angle=0)=>{
      s(x+dx,y+up,z+attached*(d/2+out),width,rise,depth,c,mode,'box',0,0,attached*angle)
    }
    entry(0,1.621,-.268,4.51,3.24,.588,metal)
    entry(0,3.59,.15,5.51,.771,.593,brand,F.banner)
    entry(0,3.181,.186,4.84,.139,.571,[.973,.751,.415],F.lamp)
    entry(0,.097,1.33,5.44,.217,2.96,stone)
    entry(0,.204,.779,5.31,.168,1.77,pearl)
    entry(0,3.971,3.275,brick?w*.47:w*.397,.267,2.4,brand,brick?F.shop:F.plain,brick?.179:.017)
    if(brick)entry(0,3.651,4.425,w*.471,.383,.148,brand,F.shop)
    for(const side of sides){
      entry(side*1.081,1.677,.056,2.016,2.936,.125,blue,F.glass)
      entry(side*.265,1.416,.191,.104,.834,.147,pearl)
      entry(side*w*.164,1.877,4.08,.265,3.782,.268,steel)
      entry(side*w*.344,2.89,.176,w*.145,.797,1.57,brand,brick?F.shop:F.banner,brick?.181:0)
      entry(side*w*.353,.456,3.77,w*.168,.819,1.39,brick?walnut:stone)
      entry(side*w*.353,1.033,3.77,w*.15,.632,1.22,green,F.lawn)
      if(h>38||style===3){
        b(x+side*(w*.5-.61),y+h*.5,z,1.69,h+.55,d+1.03,trim)
        if(style===0||style===5)b(x+side*w*.5,y+h*.5,z,1.58,h+1,d*.22,metal)
      }
      if(style===3)for(const k of sides)b(x+side*w*.23,y+h*.5,z+k*d*.5,1.2,h+.53,1.19,pearl)
      if(hotel){
        // Balconies wrap two bays, leaving a visible central stairwell.
        const floors=Math.max(2,Math.round((h-5.7)/3.87))
        for(let j=1;j<floors;j+=h>80?2:1){
          const h0=y+5.7+(h-5.7)*j/floors,dx=x+side*.203*w,dz=z+attached*(d*.5+.85)
          s(dx,h0,dz,w*.32,.45,2.35,pearl)
          const planter=(j+side+floors)%4===0
          const guard=planter?copper:side>0?steel:metal
          s(dx,h0+.56,dz+attached*.923,w*.314,.69,.144,guard)
          fit(dx,h0+.798,dz+attached*.14,w*.315,1.19,1.97,planter?sand:pearl,0,'balustrade',attached===1?0:Math.PI)
          if(planter){
            s(dx,h0+.974,dz+attached*.673,w*.19,.55,.51,wood)
            s(dx,h0+1.347,dz+attached*.673,w*.187,.413,.473,green)
          }
        }
      }
    }
    if(hotel||style===0){
      for(let level=hotel?13:28;level<h-4;level+=hotel?15.5:31)
        b(x,y+level,z,w+1.29,hotel?.78:1.43,d+1.28,hotel?pearl:stone)
    }
    if(brick&&h<27&&r()<.74){
      const slope=.36,rise=w*.5*Math.tan(slope),tile=r()<.61?oxide:metal
      for(const k of sides)b(x+k*w*.25,top+.85+rise*.5,z,(w*.5+1.5)/Math.cos(slope),.76,d+2,tile,F.shingle,'box',0,-slope*k)
      b(x,top+.86+rise*.5,z,w,rise,d,color,0,'gable')
      b(x,top+1+rise,z,.72,.68,d+2.22,tile)
      for(const k of sides)for(const j of [-1,0,1]){
        const dx=k*w*.279,yy=top+.95+(w*.5-Math.abs(dx))*Math.tan(slope)
        fit(x+dx,yy+.53,z+j*d*.246,3.3,2.27,3.37,sand,0,'dormer',k*Math.PI*.5)
      }
      b(x-w*.21,top+rise*.93,z-d*.29,1.84,3.7,1.92,copper)
      blocks.at(-1)[4]+=rise
    }else roof(x,top+.9,z,w,d,r,hotel)
  }

  // A fluted, stepped stone spire, with five setbacks and a copper lantern.
  function beacon(x,y,z){
    const cuts=[[103,86,18],[69,63,63],[56,52,118],[42,40,47],[32,29,32],[19,17,22]]
    let h=y
    cuts.forEach(([w,d,rise],j)=>{
      b(x,h+rise/2,z,w,rise,d,j===0?stone:sand,F.deco)
      b(x,h+rise,z,w+1.9,1.79,d+1.9,pearl,F.slate)
      b(x,h+rise-2.2,z,w+1.09,1.44,d+1.09,j<2?metal:copper)
      for(const k of sides)for(let i=-2;i<=2;i++){
        const rib=i===0?3.5:1.54
        b(x+i*w*.204,h+rise*.5,z+k*d*.5,rib,rise+1.52,2.14,i?pearl:copper)
        b(x+k*w*.5,h+rise*.5,z+i*d*.204,2.14,rise+1.56,rib,i?pearl:copper)
      }
      h+=rise
      blocks.push([x,z,w*.5+1,d*.5+1,h+1])
    })
    for(let j=0;j<5;j++)b(x,h+2+j*3.4,z,17-j*2.5,3.5,16-j*2.37,j%2?gold:copper,j%2?F.lamp:0,'tank')
    mast(x,h+17,z,44)
  }
  function gateway(x,y,z){
    for(const side of sides){
      const xx=x+32*side
      b(xx,y+100,z,38,200,65,blue,F.curtain)
      b(xx,y+2.6,z,43,5.2,72,pearl)
      b(xx,y+209,z,30,18,59,aqua,F.ribbon)
      b(xx,y+219,z,32,2,61,pearl)
      for(const k of sides){
        b(xx+side*18,y+112,z+k*28,3.5,224,6,pearl)
        for(let j=0;j<5;j++)beam(xx-18,y+j*40,z+k*33,xx+18,y+j*40+40,z+k*33,1.39,stone)
      }
      blocks.push([xx,z,20,33,y+224])
    }
    for(const elevation of [109,189]){
      b(x,y+elevation,z,27,9,23,aqua,F.glass)
      for(const sign of sides)b(x,y+elevation+4.97*sign,z,28,1.31,25,pearl)
      blocks.push([x,z,14,12.5,y+elevation+5.63,y+elevation-5.63])
    }
    // The low atrium still leaves an open slot under each suspended bridge.
    b(x,y+11,z,28,22,47,metal,F.curtain)
    blocks.push([x,z,13,24,y+22])
  }
  function sail(x,y,z){
    b(x,y+7,z,99,14,89,metal,F.glass)
    blocks.push([x,z,50,45,y+14])
    for(let j=0;j<8;j++){
      const w=75-6.74*j,h=y+14+j*28
      b(x-35+w*.5,h+14,z,w,28,51,aqua,F.curtain)
      b(x-35+w*.5,h+27.5,z,w+1.51,1.36,53,pearl)
      blocks.push([x-35+w*.5,z,w*.5,26.6,h+28])
    }
    for(const k of sides){
      beam(x+47,y+6,z+k*28,x-18,y+260,z+k*28,3.3,pearl)
      beam(x-35,y+5,z+k*28,x-32,y+258,z+k*28,3.3,pearl)
      for(let j=0;j<=7;j++)
        beam(x-33,y+14+j*28,z+k*27,x+37-j*7,y+42+j*28,z+k*27,1.7,stone)
    }
    b(x-25,y+242,z,15,28,23,blue,F.glass)
    mast(x-25,y+255,z,37)
  }
  function observation(x,y,z){
    const tier=(h,w,height,c,mode,shape='drum')=>b(x,y+h,z,w,height,w,c,mode,shape)
    tier(6,91,12,steel,F.ribbon)
    tier(92,19,162,pearl,F.deco,'taper')
    blocks.push([x,z,46,46,y+12],[x,z,10,10,y+176])
    for(let j=0;j<6;j++){
      const a=j*tau/6
      beam(x+33*Math.sin(a),y+11,z+33*Math.cos(a),x+7*Math.sin(a),y+164,z+7*Math.cos(a),3.2,pearl)
    }
    tier(171,48,16,stone,0,'flare')
    tier(180,68,4,pearl)
    tier(187,63,10,blue,F.glass)
    tier(193,68,2,gold,F.lamp)
    tier(197,60,6,steel,F.vent,'taper')
    tier(205,30,10,blue,F.curtain)
    tier(211,33,2,pearl)
    tier(219,13,14,oxide,0,'taper')
    mast(x,y+226,z,58)
    roundHit(x,z,68,68,y+212,y+163)
    blocks.push([x,z,6.5,6.5,y+226,y+212])
  }
  function spiral(x,y,z){
    for(let j=0;j<17;j++){
      const h=y+14*j,w=64-j*1.2
      b(x,h+7,z,w,14,w,blue,F.curtain,'box',j*.084)
      b(x,h+13.9,z,w+2.47,1.24,w+2.47,pearl,F.slate,'box',j*.084)
    }
    b(x,y+241,z,37,5,37,steel,F.vent,'drum')
    b(x,y+244,z,28,1.24,28,aqua,F.landing,'drum')
    blocks.push([x,z,39,39,y+171],[x,z,29,29,y+245])
  }
  function wheel(x,y,z){
    const radius=49,center=y+57
    for(const k of sides){
      b(x,center,z+k*3.5,99,99,99,pearl,0,'loop')
      for(const j of sides)beam(x+j*19,y,z+k*13,x,center,z+k*4.74,2.9,pearl)
    }
    beam(x,center,z-7,x,center,z+7,5.63,oxide)
    for(let j=0;j<28;j++){
      const a=tau*j/28,xx=x+radius*Math.cos(a),yy=center+radius*Math.sin(a)
      beam(x,center,z,xx,yy,z,.43,stone)
      b(xx,yy,z,3.8,3.28,7.85,j%2?gold:oxide)
      b(xx,yy+.31,z,3.92,1.38,8.02,blue,F.glass)
    }
    b(x,y+1.52,z,77,3.01,33,stone)
    for(let j=-4;j<=4;j++){
      const dy=Math.sqrt(51*51-(j*11)**2)
      blocks.push([x+j*11,z,5.5,5,center+dy,center-dy])
    }
    blocks.push([x,z,21,13,y+49])
  }
  function stadium(x,y,z){
    b(x,y+.22,z,120,.45,102,oxide,F.plain,'drum')
    b(x,y+.56,z,80,.5,43,green,F.pitch)
    for(let i=0;i<44;i++){
      const a=tau*i/44,u=Math.sin(a),v=Math.cos(a)
      for(let j=0;j<3;j++){
        b(x+(47+j*5)*u,y+3+j*4.8,z+(35+j*5)*v,8.85,5.51,5.56,j===1?pearl:blue,F.seat,'box',a)
      }
      const h=20+4*Math.sin(a*2)
      b(x+60*u,y+h*.5,z+48*v,9,h,3.25,steel,F.ribbon,'box',a)
      b(x+53*u,y+h+.64,z+41*v,9.12,1.43,19,pearl,0,'box',a,0,-.18)
      beam(x+62*u,y,z+50*v,x+52*u,y+h+3,z+40*v,1.03,pearl)
    }
    for(const k of sides)for(const j of sides){
      b(x+46*k,y+16,z+38*j,1.12,32,1.15,metal)
      b(x+46*k,y+33,z+38*j,12,3.52,2.26,pearl,F.lamp)
    }
    roundHit(x,z,125,102,y+24)
  }
  return {building,beacon,gateway,sail,observation,spiral,wheel,stadium}
}
