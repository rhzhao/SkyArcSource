import {beachfront} from './beachfront.js'
import {footprint} from './urbanEdge.js'
import {F} from './urbanMaterial.js'
import {steel,pearl,sand,stone,metal,ink,gold,blue,aqua,oxide,pool,copper,green,wood} from './urbanSkyline.js'
import {fairgrounds} from './strandFair.js'

const sides=[-1,1]
const moss=[.092,.259,.107],lime=[.35,.485,.115],coral=[.81,.258,.113],cream=[.929,.831,.656],teal=[.056,.365,.394]
const wall=[cream,[.76,.501,.298],[.867,.585,.392],pearl,[.73,.332,.244],[.525,.764,.742],[.77,.722,.519],[.45,.56,.633]]
const trim=[teal,oxide,ink,copper,[.237,.42,.245],[.188,.277,.358]]
export const families=['Mariner gables','Soho lofts','Terrace hotels','Garden suites','Sunshade offices',
  'Art deco cinemas','Lantern arcades','Canal houses']
const choose=(set,r)=>set[Math.floor(set.length*r())]

// Lots use a street-facing frame. Road corridors, trees, fine geometry and
// the collision boxes share the transform. Never align infill to world axes.
export function strand(parts,survey,lots,ground,roads,random){
  const record={parcels:[],types:families,counts:families.map(()=>0),seafront:0,interior:0,trees:0,sites:[]}
  let U,V,Y
  function open(x,y,z,angle,w,d,low,finish=F.paver){
    const lot=footprint(x,z,angle,w,d)
    survey.reserve(lot);lots.push(lot)
    parts.site(x,z,angle)
    U=x;V=z;Y=y
    const h=y-low+.48
    b(0,-h*.5,0,w-.35,h,d-.35,finish===F.lawn?[.188,.34,.142]:[.495,.478,.43],finish)
  }
  const local=draw=>(x,y,z,...rest)=>draw(U+x,Y+y,V+z,...rest)
  const b=local(parts.add),s=local(parts.fine),fit=local(parts.fitting),near=local(parts.closeup)
  function line(x,y,z,a,h,c,width,paint,finish=0){parts.beam(U+x,Y+y,V+z,U+a,Y+h,V+c,width,paint,finish)}
  function hit(x,z,w,d,h,base=0){parts.blocks.push([U+x,V+z,w*.5,d*.5,Y+h,Y+base])}
  function tree(x,z,h,y=0){parts.urban.push(U+x,Y+y,V+z,h);record.trees++}
  const ctx={open,close:parts.close,b,s,fit,near,line,hit,tree,record,survey,ground,random}
  fairgrounds(ctx)
  const r=random(83107)
  function planter(x,z,w,level,colour){
    s(x,level+.38,z,w,.74,1.01,sand)
    s(x,level+.97,z,w-.19,.67,.95,moss)
    for(let i=0;i<4;i++)
      near(x+w*(i-1.5)*.212,level+1.32,z,w*.201,.48,.72,i%2?colour:lime,0,'dome')
  }
  function eaves(w,d,h,paint,barn){
    const n=barn?2:1
    const width=w/n,rise=width*(barn?.28:.24),len=Math.hypot(rise,width/2)
    for(let j=0;j<n;j++){
      const u=width*(j-(n-1)/2)
      for(const k of sides){
        const angle=-k*Math.atan2(rise,width/2)
        b(u+k*.25*width,h+rise*.5+.12,0,len+.45,.37,d+.68,paint,F.shingle,'box',0,angle)
        b(u,h+rise*.5,k*d*.5,width,rise,.24,cream,0,'gable',k===1?0:Math.PI)
        fit(u,h+rise*.32,k*(d*.5+.17),width*.195,rise*.41,.19,teal,0,'grille',k===1?0:Math.PI)
        s(u+k*(width*.5+.2),h-.16,0,.19,.25,d+.94,metal)
        if(j===0&&k===1){
          s(u+width*.23,h+rise*.56,-d*.104,len*.63,.154,d*.45,blue,F.solar,'box',0,angle)
          fit(u+width*.251,h+rise*.54,d*.31,width*.23,2.13,2.85,cream,0,'dormer',Math.PI*.5)
        }
      }
      b(u,h+rise+.23,0,.38,.4,d+.71,paint)
      b(u-width*.22,h+rise*.63+1.1,-d*.245,1.07,rise*.51+2,1.04,oxide,F.brick)
      s(u-width*.22,h+rise*.885+2.14,-d*.245,1.32,.23,1.34,sand)
    }
    return rise+2.3
  }
  function terrace(w,d,h,style,tone){
    b(0,h+.21,0,w+.66,.47,d+.88,steel,F.slate)
    const deck=h+.48
    for(const k of sides){
      s(k*(w*.5-.22),deck+.49,0,.46,.978,d,pearl)
      s(0,deck+.486,k*(d*.5-.15),w-.98,.977,.32,pearl)
    }
    const z=-d*.25
    b(-w*.25,deck+1.66,z,w*.31,3.32,d*.32,tone,F.vent)
    s(-w*.25,deck+3.4,z,w*.33,.28,d*.344,stone,F.slate)
    fit(w*.17,deck+.75,z,w*.326,1.52,d*.235,stone,0,'plantRoom')
    fit(w*.05,deck+.28,z,w*.17,.47,d*.112,metal,0,'pipeRack')
    if(style===2){
      b(0,deck+.28,d*.17,w*.756,.59,d*.35,sand,F.paver)
      b(w*.072,deck+.59,d*.17,w*.51,.19,d*.276,pool,F.water)
      for(let i=-1;i<=1;i++)s(-w*.304,deck+.78,d*(i*.105+.17),2.4,.48,.81,pearl)
    }else if(style===3||style===6){
      b(0,deck+.32,d*.169,w*.773,.63,d*.384,green,F.lawn)
      planter(-w*.19,d*.24,w*.39,deck+.65,coral)
      for(let i=-1;i<=1;i++){
        const u=w*.245+i*w*.08
        s(u,deck+3.12,d*.16,.23,.23,d*.31,wood)
        s(u,deck+1.78,d*.32,.21,2.9,.192,wood)
      }
      s(w*.246,deck+3.33,d*.16,w*.25,.23,d*.36,cream)
    }else{
      for(let i=-1;i<=1;i++)s(0,deck+.86,d*(.083*i+.19),w*.69,.207,d*.079,blue,F.solar,'box',0,0,.23)
      s(-w*.39,deck+2.18,d*.22,.099,4.31,.099,metal)
      s(-w*.39,deck+4.33,d*.22,.32,.28,.32,coral,F.lamp)
    }
    return 4.5
  }
  function tenement(w,d,floors,style){
    const paint=choose(wall,r),mark=choose(trim,r),accent=choose([coral,teal,gold,wood],r)
    const type=[F.brick,F.brick,F.ribbon,F.deco,F.curtain,F.deco,F.glass,F.brick][style]
    const story=style===0||style===1||style===7?3.52:3.87
    const h=4.72+floors*story,f=d*.5
    b(0,2.24,0,w-.54,4.46,d-.51,style===5?ink:teal,F.glass)
    b(0,4.49,0,w+.47,.49,d+.65,mark)
    b(0,4.72+(h-4.72)*.5,0,w,h-4.72,d,style===4?blue:paint,type)
    const bays=Math.max(2,Math.round(w/4.6))
    for(let j=0;j<=bays;j++){
      const u=(w-.66)*(j/bays-.5)
      s(u,2.18,f-.03,.42,4.32,.69,cream)
      if(j<bays)fit(u+w/(bays*2),2.26,f+.053,w/bays*.92,4.27,.309,mark,0,'arcade')
      if(j===0||j===bays||style===4||style===5||style===6){
        const ext=style===5?3.43*(1-Math.abs(j/bays-.5)*2):0
        b(u,(4.54+h+ext)*.5,f+.157,.451,h-4.54+ext,.559,style===4?copper:cream)
        if(style===5)fit(u,(5+h)*.5,f+.462,.154,h-5,.135,accent,F.lamp)
      }
    }
    const shade=style===6||style===0||style===1
    if(shade){
      const n=bays*4
      for(let j=0;j<n;j++)s((j-(n-1)*.5)*w/n,3.39,f+1.16,w/n+.013,.14,2.48,j%2?cream:mark,0,'box',0,0,.258)
    }else{
      s(0,3.51,f+1.12,w+.92,.359,2.8,style===5?accent:mark)
      fit(0,3.49,f+2.54,w+.94,.178,.146,cream,F.lamp)
    }
    s(.12*w,1.53,f-.158,w*.187,3.06,.385,ink)
    fit(.12*w,1.62,f+.056,w*.18,3.25,.37,stone,0,'porch')
    for(let i=0;i<floors;i++){
      const y=4.72+i*story
      if(style===2||style===3||style===7&&i%2===0){
        const W=w*(style===2?.87:.55),u=style===2?0:(i%2?1:-1)*w*.145
        b(u,y+.15,f+.762,W,.299,1.71,pearl)
        fit(u,y+.848,f+.8,W,1.14,1.6,steel,0,'balustrade')
        if(i%3===0)near(u+W*.25,y+.73,f+1.421,W*.26,.83,.68,moss,0,'flowerbox')
      }else if(style===1||style===0){
        near(0,y+story*.5,f+.061,w-.71,story*.84,.63,cream,0,'stoneWindow')
      }else if(style===4||style===6){
        fit(0,y+story*.5,f+.202,w-.61,story*.959,.89,pearl,0,'veil')
      }else if(style===5&&i===1){
        b(0,y+1.1,f+.57,w*.77,2.92,.63,mark,F.banner)
      }
      for(const k of sides){
        if(i%2===0)s(k*(w*.5+.18),y+.17,0,.51,.369,d+.48,cream)
        if(i%3===1)fit(k*(w*.5+.081),y+story*.49,-d*.19,d*.251,story*.62,.32,steel,0,'grille',k*Math.PI*.5)
      }
    }
    if(style===6||style===3){
      for(const k of sides)b(k*w*.425,h+1.04,0,w*.11,2.91,d*.91,mark,F.vent)
    }
    const rise=style===0||style===7?eaves(w,d,h,mark,style===7):terrace(w,d,h,style,mark)
    hit(0,0,w,d,h+rise)
    for(const k of sides){
      s(k*(w*.5-.27),2.8,f+.42,.24,.71,.27,gold,F.lamp)
      if(style!==0&&k===1)planter(w*.326,f+2.69,w*.25,0,accent)
      else tree(k*w*.355,f+2.62,5.2+r()*4.61)
    }
    s(-w*.079,.11,f+.96,w*.443,.218,1.83,sand)
    record.counts[style]++
  }

  // Fill short frontages the tower generator cannot occupy. A broad
  // courtyard, a narrow gable and a shop have different viable footprints.
  for(const strand of [true,false]){
    for(const road of roads)if(!road.bridge&&!road.dedicated&&!!road.strand===strand){
      const {path,rank,width}=road
      for(const side of sides){
        let next=10,theme=Math.floor(r()*8)
        for(let i=2;i<path.length-2;i++){
          const p=path[i]
          if(p.d<next||p.open||(!strand&&(p.x<1395||p.x>3710||p.z< -5270)))continue
          if(!strand&&r()<.19)continue
          const lip=width*.5+[1.97,3.14,4.6][rank]
          for(let trial=0;trial<3;trial++){
            const back=trial===2
            const W=trial===0?17+11*r():11.2+5.2*r(),D=trial===0?18.3+r()*7:10.6+4.45*r()
            const a=lip+D*.5+4.1+(back?strand?33:42:0)
            const x=p.x+side*p.nx*a,z=p.z+side*p.nz*a,yaw=p.yaw-side*Math.PI*.5
            const w=W+2.72,d=D+7.8
            const lot=footprint(x,z,yaw,w,d)
            if(survey.busy(lot))continue
            let high=ground(x,z),low=high
            for(const l of sides)for(const m of sides){
              const g=ground(x+l*lot.a*lot.c+m*lot.b*lot.s,z-l*lot.a*lot.s+m*lot.b*lot.c)
              high=Math.max(high,g);low=Math.min(low,g)
            }
            if(low<7.4||high-low>2.45||Math.abs(high-p.y)>3.6)continue
            if(!strand&&record.interior>=560)break
            if(r()<.29)theme=(theme+Math.floor(1+r()*6))%8
            const style=r()<.65?theme:Math.floor(r()*8)
            const floors=1+Math.floor(r()*(strand?(z>66?3:5):p.z< -1900&&p.z> -4100?7:3))
            open(x,Math.max(high+.52,p.y+.09),z,yaw,w,d,low)
            tenement(W,D,floors,style)
            parts.close()
            record.parcels.push({...lot,strand,style})
            record[strand?'seafront':'interior']++
            next=p.d+W+2.72
            break
          }
        }
      }
    }
  }
  beachfront(parts,record,ground,survey,random)
  return record
}
