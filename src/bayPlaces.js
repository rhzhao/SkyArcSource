import {footprint} from './urbanEdge.js'
import {F} from './urbanMaterial.js'
import {pearl,sand,stone,steel,metal,ink,gold,blue,aqua,pool,oxide,copper,green,wood,red} from './urbanSkyline.js'

const cream=[.956,.867,.701],lime=[.318,.532,.192],pine=[.046,.277,.106]
const clay=[.74,.264,.127],ice=[.26,.67,.68],white=[.97,.96,.884],teal=[.03,.25,.3]
const facades=[oxide,cream,ice,[.957,.627,.268],[.78,.424,.307],pearl,[.42,.565,.628]]
const sides=[-1,1],tau=Math.PI*2
export function bayPlaces(parts,surveyor,lots,ground,random){
  const {blocks,urban,parked}=parts,rand=random(4338)
  const places=[],counts={buildings:0,palms:0,parasols:0,yachts:0,canopies:0,courts:0,stalls:0}
  // Work in a site's street-facing frame. Render instances, trees,
  // parked cars and collision boxes are transformed together on close.
  let siteX=0,siteY=0,siteZ=0
  const place=record=>(x,y,z,...args)=>record(siteX+x,siteY+y,siteZ+z,...args)
  const b=place(parts.add),s=place(parts.fine),fit=place(parts.fitting),near=place(parts.closeup)
  const tree=(x,z,h)=>urban.push(siteX+x,siteY,siteZ+z,h)
  const beam=(x,y,z,u,h,v,w,c)=>parts.beam(siteX+x,siteY+y,siteZ+z,siteX+u,siteY+h,siteZ+v,w,c)
  function wall(x,z,w,d,h,base=0){
    blocks.push([siteX+x,siteZ+z,w*.5,d*.5,siteY+h,siteY+base]);counts.buildings++
  }
  function start(id,x,y,z,w,d,yaw=0,finish=F.paver,reserved=false){
    const lot=footprint(x,z,yaw,w,d)
    surveyor.reserve(lot)
    if(!reserved&&finish>=0)lots.push(lot)
    places.push({id,x,y,z,w,d,yaw})
    siteX=x;siteY=y;siteZ=z;parts.site(x,z,yaw)
    if(finish>=0)b(0,-.76,0,w,1.52,d,finish===F.lawn?green:stone,finish)
  }
  function palm(x,z,H=12){
    counts.palms++
    const lean=rand()*1.8-.9
    beam(x,0,z,x+lean,H,z,.45,wood)
    for(let j=0;j<17;j++){
      const a=j*2.39996+H,l=H*(.305+.124*rand())
      b(x+lean,H,z,1.36+rand()*.74,.84+rand()*1.32,l,j%3===1?lime:j%3===0?pine:green,0,'frond',a,0,(j%5-2)*.22)
    }
    for(let i=0;i<6;i++)s(x+lean+.27*Math.cos(i),H-.17,z+.28*Math.sin(i),.43,.55,.41,copper,0,'tank')
  }
  function umbrella(x,z,h,col){
    counts.parasols++
    s(x,h+1.47,z,.123,2.94,.123,wood)
    b(x,h+3.08,z,4.62,1.43,4.62,col,0,'cone')
    s(x,h+2.37,z,4.64,.17,4.64,white,0,'drum')
    s(x,h+.74,z,1.52,.18,1.52,sand,0,'drum')
    for(const k of sides){
      s(x+k*1.28,h+.45,z,.69,.87,.77,wood)
      s(x+k*1.54,h+1.17,z,.16,.61,.79,col)
    }
  }
  function tileRoof(x,z,y,w,d,col=clay){
    const rise=w*.229
    for(const k of sides){
      b(x+k*w*.25,y+rise*.5,z,w*.57,.48,d+.92,col,F.shingle,'box',0,-k*.43)
      b(x,y+rise*.5,z+k*d*.5,w,rise,.3,cream,0,'gable',k<0?Math.PI:0)
    }
    s(x,y+rise+.12,z,.58,.4,d+1,col)
  }
  function shop(x,z,w,d,floors,col,mark,flat=false){
    const h=4.5+floors*3.54,front=z+d*.5
    wall(x,z,w,d,h+(flat?1:w*.23))
    b(x,2.25,z,w,4.5,d,teal,F.glass)
    b(x,h*.5+2.25,z,w,h-4.5,d,col,F.brick)
    b(x,4.53,z,w+.5,.52,d+.45,cream)
    for(const k of sides){
      b(x+k*(w*.5-.36),2.11,front+.35,.68,4.22,1.02,col)
      for(let j=0;j<floors;j++){
        const px=x+k*w*.245,py=6.22+j*3.54
        fit(px,py,front+.12,w*.31,2.37,.55,cream,0,'window')
        for(const side of sides)s(px+side*w*.177,py,front+.23,.42,2.06,.28,mark,F.vent)
        if(j===0||j%3===1){
          s(px,py-1.32,front+.74,w*.4,.26,1.54,cream)
          fit(px,py-.73,front+1.46,w*.38,1.04,.18,ink,0,'baluster')
          near(px,py-.82,front+1.71,w*.32,.54,.44,green,0,'flowerbox')
        }
      }
    }
    // Deep glazed shop bays, sign brackets and display cabinets.
    for(const k of sides){
      const px=x+k*w*.286
      b(px,1.88,front+.16,w*.268,2.22,.38,blue,F.curtain)
      s(px,.63,front+.41,w*.291,.53,.62,wood)
      for(let j=-1;j<=1;j++){
        s(px+j*w*.071,1.21,front+.56,.62,.72,.34,j===0?gold:k>0?cream:mark)
        s(px+j*w*.099,1.86,front+.39,.084,2.2,.093,metal)
      }
      s(px,3.12,front+.41,w*.291,.118,.28,cream,F.lamp)
    }
    s(x-w*.421,5.98,front+.99,.16,.15,2.26,metal)
    s(x-w*.42,5.23,front+1.77,.21,1.32,1.28,mark,F.banner)
    b(x,3.68,front+1.48,w-.5,.27,3.13,mark,F.shop,'box',0,0,.23)
    s(x,3.17,front+2.91,w-.46,.41,.14,mark,F.shop)
    fit(x,1.62,front+.09,2.67,3.28,.31,wood,0,'porch')
    for(let k=-1;k<=1;k++)s(x+k*w*.37,4.11,front+.42,.31,.22,.41,gold,F.lamp)
    b(x,h+.17,z,w+.41,.47,d+.5,cream)
    if(flat){
      b(x,h+.67,z-2,w*.55,.64,6,blue,F.solar,'box',0,0,.1)
      fit(x-w*.27,h+1,front-2,2.4,1.75,2.4,stone,0,'plantRoom')
    }else tileRoof(x,z,h+.34,w,d,mark===aqua?teal:clay)
    s(x-w*.34,h+2,z-d*.31,.95,4.41,1.24,stone,F.brick)
  }
  function poolDeck(x,z,w,d){
    b(x,.13,z,w+9,.26,d+11,cream,F.paver)
    b(x,.32,z,w+.8,.18,d+.8,white)
    b(x,.49,z,w,.22,d,pool,F.water)
    for(const k of sides)for(let i=0;i<5;i++){
      const u=x-w*.42+i*.21*w
      umbrella(u,z+k*(d/2+2.68),.26,i%2?oxide:teal)
      for(const j of sides)s(u+j*3.14,.64,z+k*(d/2+2.55),1.42,.58,3.82,white)
    }
  }
  function guesthouse(x,z,w,d,levels,finish){
    const H=5+levels*3.65
    b(x,2.65,z,w+2,5.3,d+2,teal,F.curtain)
    b(x,(H+5)*.5,z,w,H-5,d,finish,F.ribbon)
    for(let i=0;i<=levels;i++){
      const len=w+3
      b(x,5+i*3.65,z,len,.45,d+4.15,pearl)
      if(i===levels)break
      for(const k of sides){
        b(x,5.81+i*3.65,z+k*(d*.5+1.95),len,1.15,.19,aqua,F.glass)
        for(let j=0;j<Math.floor(w/6);j++)s(x-w*.5+j*6+2,6.9+i*3.65,z+k*(d*.5+.94),.26,3.53,2.11,cream)
      }
    }
    for(const k of sides)b(x+k*w*.47,H/2,z,w*.065,H+1,d+2,cream,F.deco)
    b(x,H+1.86,z,w*.39,3.56,d*.64,stone,F.vent)
    for(let j=-2;j<=2;j++){
      b(x+j*w*.174,H+.62,z+d*.399,w*.15,.43,d*.21,ink,F.solar,'box',0,0,.18)
      fit(x+j*3.09,H+3.93,z,2.61,.87,2.61,metal,0,'impeller')
    }
    wall(x,z,w+2,d+3,H+4)
  }
  function sport(x,z,n){
    for(let j=0;j<n;j++){
      counts.courts++
      const u=x+(j-(n-1)*.5)*22
      b(u,.21,z,21,.42,41,aqua)
      b(u,.47,z,14,.11,29,[.108,.316,.489])
      for(const k of sides){
        for(const v of [7,5.31])s(u+k*v,.56,z,.14,.072,29.11,pearl)
        for(const v of [14.5,7.5])s(u,.56,z+k*v,v>10?14.12:10.68,.072,.158,white)
        for(let i=-2;i<=2;i++)s(u+i*5,2.14,z+k*20,.16,4.27,.16,ink)
        for(let i=1;i<=7;i++)s(u,i*.58,z+k*20,20.12,.07,.11,metal)
      }
      s(u,.56,z,.132,.072,15,white)
      b(u,1.14,z,16,1.1,.116,metal,F.vent)
      b(u,1.75,z,16,.16,.19,pearl)
    }
  }
  function belfry(x,z,H){
    b(x,H/2,z,12,H,12,sand,F.deco)
    b(x,H-6,z,13,.72,13,cream)
    b(x,H+.4,z,13,.92,13,white)
    b(x,H+7,z,14,13,14,teal,0,'cone')
    s(x,H+14,z,.48,4.4,.48,gold)
    for(let i=0;i<4;i++){
      const a=i*Math.PI*.5,c=Math.cos(a),u=Math.sin(a)
      b(x+u*6.12,H-2.86,z+c*6.12,4.63,.48,4.63,ink,0,'drum',a,0,Math.PI/2)
      s(x+u*6.41,H-2.86,z+c*6.41,4.01,.18,4.01,cream,F.lamp,'drum',a,0,Math.PI/2)
      for(const [roll,dx,dy] of [[.87,-.51,.38],[-.79,.46,.55]])
        s(x+u*6.6+dx*c,H-2.86+dy,z+c*6.6-dx*u,.18,1.64,.22,ink,0,'box',a,roll)
    }
    wall(x,z,12,12,H+13)
  }
  function hall(x,z,w,d,roof){
    b(x,5.8,z,w,11.6,d,teal,F.curtain)
    const count=3
    for(let i=0;i<count;i++){
      const u=x+w/count*(i-1)
      b(u,11.62,z,w/count-.18,15,d+2,roof,0,'vault')
      b(u,18.99,z,3.9,.78,d,blue,F.glass)
      for(let j=-3;j<=3;j++)s(u,11.804,z+j*d/6,w/count+.22,15.21,.47,steel,0,'vault')
    }
    for(const k of sides){
      for(let i=0;i<=10;i++)b(x-w/2+i*w/10,5.88,z+k*(d/2+.64),.77,11.88,1.13,copper)
      b(x,4.94,z+k*(d/2+2.18),w+3,.45,5.7,cream)
      s(x,4.69,z+k*(d/2+4.9),w+3,.22,.18,gold,F.lamp)
    }
    wall(x,z,w,d,19.5)
  }
  function stall(x,z,i){
    const c=[aqua,clay,gold,pine][i%4]
    b(x,1,z,6,2,4,wood,F.vent)
    b(x,3.62,z,7.26,.45,5.34,c,F.shop,'box',0,0,.18)
    for(const k of sides)s(x+k*2.74,2.33,z,.21,3.49,.24,cream)
    for(let j=-2;j<=2;j++)s(x+j,2.19,z+.61,.89,.49,1.69,[oxide,gold,green][(j+2)%3])
    counts.stalls++
  }
  // Each venue owns its entire site. Paths and courtyards are deliberately
  // left open, rather than requesting rows of generic buildings later.
  function campus(){
    for(const k of sides){
      shop(36*k,-7,16,56,4,oxide,teal)
      b(0,.14,19*k,56,.26,4,cream,F.paver)
      for(let j=-2;j<=2;j++)tree(20*k,j*8,10+rand()*6)
    }
    b(0,9,-36,83,18,16,oxide,F.brick)
    b(0,18.46,-36,85,1.21,18,teal,F.shingle)
    b(0,.38,0,23,.67,23,sand,0,'drum')
    b(0,.75,0,20,.23,20,pool,F.water,'drum')
    b(0,1.76,0,4,2.62,4,cream,0,'tank')
    b(0,3.04,0,10,1.66,10,stone,0,'flare')
    belfry(0,-27,39)
    for(let j=-4;j<=4;j++)b(j*5.91,3.29,30,.6,6.58,.66,cream)
    b(0,6.7,30,54,.75,4.8,cream)
    wall(0,-36,83,16,19)
    for(let i=-2;i<=2;i++)umbrella(i*9,38,0,i%2?teal:oxide)
  }
  const civic=[
    ['University cloister',2610,-1830,103,103,campus],
    ['Botanical glasshouse',3070,-2940,98,87,()=>{
      hall(0,-9,72,38,ice)
      for(let i=-5;i<=5;i++)tree(i*7.35,28,9+rand()*10)
    }],
    ['Old exchange',2050,-3950,116,95,()=>{
      hall(-5,-14,76,35,clay)
      belfry(41,-13,42)
      for(let q=-4;q<=4;q++)for(const z of [20,32])stall(q*11,z,q+5)
    }],
    ['Riverside athletics',1750,-2000,102,94,()=>{
      sport(0,12,4);guesthouse(0,-28,74,14,2,sand)
    }]
  ]
  for(const [id,X,Z,w,d,draw] of civic){
    for(let j=0;j<3000;j++){
      const a=j*2.39996,x=X+9*Math.sqrt(j)*Math.cos(a),z=Z+9*Math.sqrt(j)*Math.sin(a)
      const yaw=.36*Math.cos(a*.7)
      if(ground(x,z)!==22||surveyor.busy(footprint(x,z,yaw,w,d)))continue
      start(id,x,22.81,z,w,d,yaw)
      draw();parts.close();break
    }
  }
  // Western beach club, split-level hotel, sports and villa colonies.
  start('Lagoon hotel',2587,16.8,3419,117,115,-.029)
  guesthouse(0,-26,101,23,10,pearl)
  for(const k of sides){
    guesthouse(49*k,10,18,39,4,sand)
    for(let i=0;i<3;i++)palm(k*38,27+i*15,12+rand()*5)
  }
  poolDeck(0,28,55,43)
  parts.close()
  start('Tennis club',2765,16.8,3415,124,126,.085,F.lawn)
  sport(0,12,4);guesthouse(0,-34,82,19,2,clay)
  for(let i=0;i<8;i++)tree(-49+14*i,49,11+rand()*4)
  parts.close()
  start('Crescent villas',2585,16.8,3585,114,113,-.125,F.lawn)
  for(const k of sides)for(let i=-2;i<=2;i++){
    shop(20*i,k*34,14,22,1,facades[i+2+(k>0?2:0)],k>0?oxide:aqua)
    palm(20*i,k*17,9+rand()*4)
  }
  b(0,.18,0,102,.36,22,cream,F.paver)
  b(0,.46,0,82,.35,15,pool,F.water)
  parts.close()
  start('Ocean baths',2761,16.8,3600,132,128,-.05)
  for(let i=0;i<3;i++)guesthouse(-40+i*40,-26,33,41,5+2*(i%2),i===1?aqua:cream)
  poolDeck(-11,30,80,34)
  for(let i=0;i<6;i++)palm(49,-3+i*11,13)
  parts.close()
  for(const k of sides){
    start('Beach walk '+k,2670,16.56,3510+264*k,310,35,0,F.lawn)
    for(const i of sides)b(i*83,-.18,0,125,.64,5,sand,F.paver)
    for(let j=-9;j<=9;j++)if(Math.abs(j)>1){
      palm(j*15,-9*k,10+rand()*6)
      umbrella(j*15,k*8,.15,j%2===0?clay:cream)
      for(const a of sides)s(j*15+a*4,.45,k*9,2,.76,4.81,white)
    }
    parts.close()
  }
  for(const k of sides){
    for(let j=-8;j<=8;j++){
      const x=2670+k*(226-22*(j/8)**2),z=3510+j*26
      start('Strand '+k+'/'+j,x,ground(x,z)+.15,z,15,16,j*.08, -1)
      palm(0,0,9+rand()*8);palm(5,10,8+rand()*5)
      parts.close()
    }
  }
  // Painted shopfronts, produce stalls, a glazed station, and a covered
  // public market form four different blocks below the old hillside town.
  start('Old port clock',2745,12.82,-140,68,76,-.02)
  belfry(0,-18,38)
  for(const k of sides)shop(24*k,-10,14,48,3,k>0?sand:oxide,aqua)
  for(let i=-2;i<=2;i++)umbrella(11*i,29,0,i%2?gold:aqua)
  parts.close()
  start('Fish market',2891,12.82,-157,129,100,.045)
  hall(0,-14,96,47,teal)
  for(let j=-5;j<=5;j++)for(const z of [24,37])stall(j*10,z,j+5)
  parts.close()
  start('Quayside terraces',3069,12.82,-157,142,111,-.036)
  for(const k of sides){
    for(let j=-4;j<=4;j++)shop(15*j,k*31,13.8,23,1+Math.floor(rand()*3),facades[(j+4+(k>0?3:0))%7],k===1?aqua:oxide,j%3===0)
    for(let i=-3;i<=3;i++)tree(17*i+k*4,k*10,9+rand()*6)
  }
  parts.close()
  start('Ferry exchange',3224,12.82,-163,82,77,-.08)
  hall(0,-4,61,42,cream)
  for(let i=-3;i<=3;i++)stall(i*9,28,i+5)
  parts.close()
  start('Ocean row',2990,12.72,-8,636,69)
  for(let j=0;j<36;j++){
    const x=-289+16.5*j
    if(j%9===0||j%9===8){
      palm(x,-24,14+rand()*6);umbrella(x,-1,0,j%2?oxide:aqua);continue
    }
    shop(x,-16,15.9,24,1+Math.floor(rand()*4),facades[(j*3)%7],j%3?aqua:oxide,j%4===0)
    umbrella(x-3,6,0,j%3===2?cream:clay)
    if(j%2)palm(x+5,11,13+rand()*6)
    else tree(x+4,11,8+rand()*5)
  }
  for(let j=-18;j<=18;j++){
    const x=j*16
    s(x,1.23,27,5.4,.34,1.29,wood)
    for(const k of sides)s(x+2*k,.56,27,.35,1.12,1.02,metal)
    b(x+6,2.37,26,.24,4.74,.24,metal)
    b(x+6,4.94,26,.85,.85,.85,cream,F.lamp,'drum')
  }
  parts.close()
  // A stepped sea wall leaves the sand visible between the two piers.
  // The lower gangway, finger pontoons, fenders and cleats share local sea level.
  start('Sailing marina',2990,0,0,656,236,0,-1)
  for(let i=-21;i<=21;i++){
    const x=i*14.4
    if(Math.abs(x+154)<19||Math.abs(x-152)<19)continue
    const z=38+5*Math.sin(i*.82),h=ground(2990+x,z)
    b(x,h+.22,z,12,.36,7.9,sand,F.paver)
    for(const k of sides){
      b(x+k*3,h+.54,z,2,.41,4.46,white)
      b(x+k*3,h+.93,z+.47,1.91,.26,2.72,i%3?teal:oxide)
      s(x+k*3,h+1.26,z-1.36,2,.18,1.61,white,0,'box',0,0,.54)
    }
    umbrella(x,z,h+.41,i%3?cream:clay)
  }
  for(const x of [-154,152]){
    b(x,7.45,63,12,1.58,79.3,wood,0,'box',0,0,.157)
    for(let i=0;i<=14;i++){
      const z=25+i*5.42,h=13.34-(z-25)*.158
      for(const k of sides){
        s(x+k*5.84,h+.71,z,.22,1.46,.23,pearl)
        if(i<14)s(x+k*5.84,h+1.21,z+2.72,.188,.17,5.52,pearl,0,'box',0,0,.157)
        if(i%2===0)b(x+k*4.52,h*.5-1,z,.84,h+1.5,.84,metal,0,'tank')
      }
    }
    b(x,1.53,145,10,1.41,87,wood)
    b(x,1.52,184,248,1.24,8,wood)
    for(let i=-9;i<=9;i++){
      const u=x+13*i
      b(u,.39,184,1.39,4.27,1.38,ink,0,'tank')
      b(u,2.96,184,.91,1.02,.91,white,F.lamp,'tank')
      if(i%2===0)continue
      for(const k of sides){
        b(u,1.37,184+k*15,2.21,1.38,23,wood)
        b(u,.4,184+k*25,.96,4.12,1.03,metal,0,'tank')
        s(u,2.66,184+k*25,.96,.39,1.03,cream,F.lamp,'tank')
      }
    }
    for(let j=-8;j<=8;j++)for(const k of sides){
      if(Math.abs(j)<=1&&k===-1||rand()<.22)continue
      const u=x+13*j+(j%2===0?-3.7:4.2),z=184+k*(12+rand()*4)
      const length=12+rand()*6,col=j%3===0?teal:ink
      counts.yachts++
      b(u,.31,z,5.3,2.93,length,col,0,'flare')
      b(u,1.67,z,5.57,.91,length+.19,cream,0,'drum')
      b(u,2.15,z,4.92,.37,length-1.13,wood,0,'drum')
      b(u,2.97,z-1,3.67,1.39,7.4,white)
      b(u,3.57,z-1,3.82,.66,6.65,blue,F.glass)
      b(u,4.01,z-1,3.92,.29,6.81,white)
      if(j%3===0){
        b(u,4.28,z-2,3.35,2.12,4.61,teal,F.glass)
        b(u,5.56,z-2,3.71,.43,5.15,white)
      }else{
        const top=16+rand()*8
        b(u,top*.5+1.8,z,.265,top-2,.256,white)
        b(u,5.06,z+3,.49,.51,6.43,j%2?blue:clay)
        beam(u,top,z,u,2.35,z+length*.45,.089,cream)
        beam(u,top,z,u,2.35,z-length*.45,.084,cream)
        s(u+.79,top-.22,z,1.61,.79,.13,j%2?oxide:gold)
      }
    }
  }
  // Three sculptural shells sit over a low, glazed base. The paired
  // inclined ribs meet at a tall inland spine and open towards the boats.
  const X=3440,Z=-158,Y=12.72
  parts.close()
  start('Tide hall',X,Y,Z,133,137,.18)
  b(0,-6.55,0,132.8,11,136.7,stone,F.vent)
  b(0,6.98,0,105,14,111,teal,F.curtain,'drum')
  b(0,14.63,0,110,1.55,114,cream,0,'drum')
  for(let j=-1;j<=1;j++){
    const x=j*33,H=j?27:44
    for(let i=0;i<29;i++){
      const t=(i+.5)/29,z=(t-.5)*95
      const h=H*(1-t*.84)*Math.sin(Math.PI*(t*.85+.146))
      const dy=H*(-.84*Math.sin(Math.PI*(t*.85+.146))+(1-t*.84)*Math.PI*.85*Math.cos(Math.PI*(t*.85+.146)))/95
      for(const k of sides){
        const w=17+Math.sin(t*Math.PI)*4
        const a=Math.atan2(.89*h,w)
        b(x+k*w*.5,15+.544*h,z,Math.hypot(w,.89*h)+.45,1.59,4.09,white,0,'box',0,-k*a,-Math.atan(dy*.54))
        if(i%3===0)beam(x,16+h,z,x+k*w,16+.1*h,z,.47,stone)
      }
      b(x,15+h*.48,z,1.28,h+.41,3.54,teal,F.glass)
    }
  }
  wall(0,0,104,108,46)
  for(let i=0;i<20;i++){
    const a=i/20*tau
    b(Math.sin(a)*52,7,Math.cos(a)*55,1.26,14,1.39,copper)
  }
  parts.close()

  // Airport arrivals: attached pavement, colour-coded taxi shelters,
  // two parking structures and shuttle bays flanking the concourse loop.
  for(const [mid,span,col] of [[5935,300,gold],[6470,326,teal]]){
    for(let i=-2;i<=2;i++){
      const z=mid+i*(span/5)
      const y=ground(1415,z)+.65
      start('Drop-off '+z,1414,y,z,9,44,0,-1)
      b(0,-.73,0,10,1.48,42,stone,F.paver)
      b(-3.29,2.51,0,4.54,5.07,34,blue,F.curtain)
      b(.66,5.46,0,12.91,.53,45.92,pearl,0,'box',0,.06)
      for(let j=-3;j<=3;j++){
        b(4,2.65,j*6,.38,5.34,.56,steel)
        beam(4,3.51,j*6,6.7,5.46,j*6,.31,white)
        s(0,5.99,j*6,11.59,.28,.26,steel,0,'box',0,.06)
        b(3.76,.62,j*6+1.59,.32,1.28,.31,metal)
      }
      for(const k of sides){
        b(2.3,1.01,k*12,.91,1.76,5.1,metal,F.vent)
        b(6.9,5.73,k*11.35,.55,.86,22.67,col)
        s(6.91,5.23,k*11.35,.49,.17,22.59,white,F.lamp)
      }
      counts.canopies++;parts.close()
    }
  }
  for(const [x,z,levels,width,length,base] of [[1467,5890,3,30,143,29],[1464,6510,4,24,162,30]]){
    start('Parking deck '+z,x,base,z,width,length,0,-1)
    b(0,-4.05,0,width,8.12,length,steel,F.vent)
    for(let level=0;level<=levels;level++){
      const y=level*4.26
      b(0,y,0,width+.65,.68,length,stone,F.parking)
      for(const k of sides){
        b(k*width/2,y+.51,0,.47,.84,length+.44,white)
        s(k*width/2,y+1.14,0,.57,.46,length+.48,level%2?aqua:gold)
        for(let i=-7;i<=7;i++){
          const v=i*length/16
          if(level!==levels)b(k*(width*.5-.46),y+2.2,v,.85,4.2,.81,pearl)
          if(rand()<.82)parked.push({x:x+k*(width*.5-4.38),z:z+v,y:base+y+.36,yaw:k*Math.PI/2,type:i%3===0?5:0,tint:facades[(i+7+level)%7]})
        }
      }
    }
    b(0,levels*2.17+1.96,-length*.415,8.46,levels*4.26+4,17,aqua,F.curtain)
    wall(0,0,width,length,levels*4.26+4,-8)
    parts.close()
  }
  start('Shuttle plaza',1461,27.55,6188,27,251,0,-1)
  b(0,-2.17,0,25,4.34,249,stone,F.paver)
  for(let j=-4;j<=4;j++){
    const z=j*26
    b(0,4.91,z,7,.59,24,pearl,0,'vault')
    for(const k of sides){
      b(2.8*k,2.44,z+9,.32,4.91,.31,steel)
      parked.push({x:1461+k*8,y:27.57,z:6188+z,yaw:k>0?Math.PI:0,type:3,tint:k>0?teal:gold})
    }
    s(0,1.27,z,.77,1.87,12,steel)
    s(0,3.3,z,1.14,1.13,4.81,teal,F.banner)
  }
  parts.close()


  // Hillside garden housing gives the port a staggered skyline. Keep a
  // pedestrian corridor through each court, rather than walling off the sea.
  for(const [x,z,levels,angle] of [[2735,-281,4,.095],[2880,-291,6,.15],[3035,-286,5,-.1],[3176,-297,3,.12]]){
    const h=ground(x,z)+1.24
    start('Hill garden '+x,x,h,z,114,50,angle,F.lawn)
    for(const k of sides){
      guesthouse(k*28,-3,41,17,levels+(k===1?1:0),k>0?stone:cream)
      for(let i=0;i<4;i++)tree(k*(9+i*13),16,9+rand()*9)
    }
    b(0,.12,0,9,.24,49,sand,F.paver)
    parts.close()
  }
  // Native planting on the upper sand, paths to the loop, lifeguard huts
  // and a wooden belvedere break up the long outer side of the island.
  start('Palm promenade',2670,16.01,3510,528,652,0,-1,true)
  for(const k of sides){
    for(let j=-9;j<=9;j++){
      const z=j*22,x=k*(236-32*(j/9)**2)
      for(let i=0;i<7;i++){
        const u=x+rand()*22-11,v=z+rand()*20-10
        const h=ground(2670+u,3510+v)-16
        if(h> -1.7) b(u,h+.53,v,2.8+rand()*4,1+rand()*2.2,2.9+rand()*3,rand()<.5?green:pine,0,'dome')
      }
      if(j%3===0&&Math.abs(j)<8){
        const v=x+k*13,h=ground(2670+v,3510+z)-16.01
        b(v,h+1.77,z,10,3.62,7,cream,F.ribbon)
        b(v,h+3.79,z,12,1.04,8.4,j%2?teal:clay,F.shingle)
        s(v,h+3.36,z,12.05,.31,8.53,white)
        s(v,h+.27,z,13.54,.55,10.58,wood)
      }
    }
    for(const side of sides){
      for(let i=0;i<8;i++){
        const x=side*(43+15*i),z=k*(220+Math.sin(i*.7+side*3)*13)
        if(i!==4)tree(x,z,10+rand()*9)
        tree(x+rand()*6,z+k*(9+rand()*6),4+rand()*7)
      }
      b(58*side,.187,244*k,5,.37,39,wood)
    }
    for(let i=-6;i<=6;i++){
      if(Math.abs(i)<2)continue
      const x=i*22,z=k*309
      const y=ground(2670+x,3510+z)-16
      for(const a of sides)b(x+4*a,y+.24,z,2.85,.52,6.4,cream,F.shingle)
      umbrella(x,z,y+.16,i%2?gold:teal)
    }
  }
  parts.close()
  // The public concourse has three through-paths to the shops. Benches,
  // railing, twin beds, sunshades and the lighting line share a module.
  start('Harbour gardens',2990,12.73,-8,636,69,0,-1,true)
  for(let i=-17;i<=17;i++){
    const x=i*17
    if(Math.abs(Math.abs(x)-152)<16)continue
    if(i%3){
      b(x,.38,20,9.85,.77,3.94,cream,F.paver)
      b(x,.91,20,9.3,.29,3.32,pine,F.lawn)
      for(let j=-3;j<=3;j++){
        b(x+j*1.21,1.02,20,1.72,1.29+rand()*1.69,2.63,i%2?lime:pine,0,'dome')
        for(const k of sides)s(x+j*1.23,1.22,20+k*1.31,.61,.73,.67,j%2?red:gold,0,'dome')
      }
    }
    for(const k of sides){
      s(x+5.58*k,.85,33,.18,1.81,.16,metal)
      s(x+5.58*k,.45,16,.26,.88,.28,metal)
    }
    s(x,1.71,33,17.1,.18,.18,steel)
    s(x,.89,33,17.1,.11,.14,pearl)
  }
  for(let i=-8;i<=8;i++){
    const x=-147+18.5*i
    if(i%4===0)continue
    for(let j=0;j<4;j++){
      const k=x+4.625*(j+.5),H=6.67-.9*Math.sin(Math.PI*(j+.5)/4)
      s(k,H,13,4.86,.071,.064,ink,0,'box',0,-.147*(1.5-j))
      s(k,H-.24,13,.263,.41,.266,cream,F.lamp,'drum')
    }
    b(x,3.38,13,.19,6.76,.22,wood)
    if((i+1)%4===0)b(x+18.5,3.38,13,.19,6.76,.22,wood)
  }
  parts.close()

  // Infill only genuinely empty sites. Their orientation follows the closest
  // street and their scale comes from the depth of the remaining block.
  function innerCourts(roads){
    const r=random(54641),bands=[
      ['College',2610,-1830,440],['Exchange',2110,-3890,370],
      ['Gardens',3020,-2060,410],['Hill',2800,-3330,460],['Waterside',2010,-1760,367]
    ]
    counts.courtsBuilt=0
    for(const [name,u,v,radius] of bands){
      let built=0
      for(let j=0;j<1400&&built<7;j++){
        const a=j*2.39996,l=Math.sqrt(j/1400)*radius
        const x=u+l*Math.cos(a),z=v+l*Math.sin(a)
        if(ground(x,z)!==22)continue
        let best=Infinity,p
        for(const road of roads){
          if(road.bridge||road.dedicated||road.strand)continue
          for(let i=0;i<road.path.length;i+=3){
            const q=road.path[i],D=(x-q.x)**2+(z-q.z)**2
            if(D<best){best=D;p=q}
          }
        }
        if(best>134**2||best<35**2)continue
        const yaw=p.yaw-((x-p.x)*p.nx+(z-p.z)*p.nz>0?1:-1)*Math.PI*.5
        const w=57+12*(j%3),d=48+16*(j%2)
        const lot=footprint(x,z,yaw,w+4,d+4)
        if(surveyor.busy(lot))continue
        if(sides.some(a=>sides.some(b=>ground(x+a*lot.a*lot.c+b*lot.b*lot.s,z-a*lot.a*lot.s+b*lot.b*lot.c)!==22)))continue
        const tall=name==='Exchange'||name==='Hill'
        start(name+' '+built,x,22.73,z,w,d,yaw,built%2?F.paver:F.lawn)
        if(built%3===1){
          // Open courtyard apartments with a shared garden and roof terraces.
          const h=(tall?7:3)+Math.floor(3*r())
          const tint=facades[Math.floor(r()*7)]
          b(0,h*2,-d*.33,w-6,4*h,14,tint,F.brick)
          b(0,4*h+.29,-d*.33,w-5,.65,15,clay,F.shingle)
          wall(0,-d*.33,w-6,14,h*4+.6)
          for(const k of sides){
            const X=k*(w*.5-11)
            b(X,h*1.8,6,15,h*3.6,d*.52,tint,F.ribbon)
            wall(X,6,15,d*.52,h*3.6)
            for(let i=1;i<=h;i++)b(X,3.6*i,6,17,.47,d*.52+1,cream)
            tree(k*6,4,12+4*r())
            fit(X,h*3.6+.8,6,8,1.84,8,stone,0,'plantRoom')
          }
        }else if(built%3===0){
          const n=Math.floor((w-3)/13)
          for(let i=0;i<n;i++){
            const x=(i-(n-1)/2)*13
            shop(x,-5,12.6,23,(tall?3:1)+(i+Math.floor(x))%2+1,facades[(i+built)%7],i%2?oxide:teal)
            tree(x,17,6+5*r())
          }
        }else{
          for(let i=0;i<10;i++){
            const a=tau*i/10
            tree(Math.sin(a)*w*.37,Math.cos(a)*d*.38,10+9*r())
          }
          b(0,.23,0,32,.47,32,sand,F.paver,'drum')
          b(0,.63,0,23,.54,23,white,0,'drum')
          b(0,.99,0,21,.27,21,pool,F.water,'drum')
          for(let i=0;i<3;i++)b(0,6+i,0,11,12,16,oxide,0,'rim',i*1.07,.3+i*.24)
        }
        parts.close();counts.courtsBuilt++;built++
      }
    }
  }

  return {places,counts,innerCourts}
}
