import * as T from 'three'

export const meadowSpecies=['fescue','foxtail','wild oat','daisy','buttercup','poppy','harebell','lupine','yarrow']
export const grassCount=3
const colours=[
  [[1,.957,.824],[.941,.56,.069]],[[1,.715,.074],[.813,.389,.042]],
  [[.977,.187,.092],[.109,.076,.059]],[[.444,.483,.976],[.826,.643,.919]],
  [[.518,.287,.812],[.758,.617,.993]],[[.992,.733,.715],[.919,.754,.489]]
]
const tau=2*Math.PI
// Root offsets are per stem. Fitting them to the local slope in the shader
// lets adjacent stems stay upright even on banks and alpine shoulders.
export function meadowModel(kind,random){
  if(typeof kind==='boolean')kind=kind?grassCount:0
  const p=[],surface=[],tint=[],idx=[],r=random(8572+kind*1237)
  let x=0,z=0
  function point(u,v,w,part,light){
    surface.push(x,z,part,light)
    if(part>1)tint.push(...colours[kind-grassCount][part-2])
    else tint.push(0,0,0)
    return p.push(x+u,v,z+w)/3-1
  }
  function blade(a,h,bend,w,long){
    const c=Math.cos(a),s=Math.sin(a)
    const first=point(-w*s,-.12,w*c,0,.36)
    point(w*s,-.12,-w*c,0,.49)
    if(long){
      point(bend*c*.31-w*s*.62,h*.59,bend*s*.31+w*c*.62,0,.84)
      point(bend*c*.31+w*s*.62,h*.59,bend*s*.31-w*c*.62,0,.93)
      idx.push(first,first+1,first+2,first+2,first+1,first+3)
    }
    const tip=point(c*bend,h,s*bend,0,1.16+.26*r())
    idx.push(tip-2,tip-1,tip)
  }
  function stem(u,h,w,leaves){
    for(let j=0;j<2;j++){
      const dx=j?.008:0,dz=j?0:.008
      const k=point(-dx,-.12,-dz,0,.51)
      point(dx,-.12,dz,0,.62)
      point(u-dx,h,w-dz,0,1.17)
      point(u+dx,h,w+dz,0,1.07)
      idx.push(k,k+1,k+2,k+2,k+1,k+3)
    }
    for(let j=0;j<leaves;j++){
      const a=.73+j*2.4,v=.175+.171*j
      const k=point(u*v,v*h,w*v,0,.76)
      point(u*v+.086*Math.cos(a+.58),v*h+.12,w*v+.086*Math.sin(a+.58),0,1.14)
      point(u*v+.176*Math.cos(a),v*h+.153,w*v+.176*Math.sin(a),0,1.06)
      idx.push(k,k+1,k+2)
    }
  }
  // A seed head, a cluster of papery florets or a pea-shaped lupine bud.
  function spindle(u,y,v,a,width,h,tipX,tipZ,part){
    const c=Math.cos(a)*width,s=Math.sin(a)*width
    const k=point(u,y,v,part,.73)
    point(u+c+tipX*.55,y+h*.57,v+s+tipZ*.55,part,1.09)
    point(u-c+tipX*.55,y+h*.57,v-s+tipZ*.55,part,1.16)
    point(u+tipX,y+h,v+tipZ,part,.99)
    idx.push(k,k+1,k+2,k+1,k+2,k+3)
  }
  function bloom(u,h,w,rad,count){
    const center=point(u,h+.018,w,3,1.13),ring=[]
    const bell=kind===6,cup=kind===4||kind===5
    const width=(cup?2.38:bell?2.71:2.26)/count
    for(let j=0;j<count;j++){
      const theta=tau*j/count
      const dx=Math.cos(theta),dz=Math.sin(theta),edge=rad*(.82+r()*.21)
      const lift=(bell?-1.27:cup?.69:.119)+.15*Math.sin(2*theta)+.24*dx
      ring.push(point(u+dx*rad*.284,h+.012,w+dz*rad*.284,3,.98))
      const k=point(u+dx*rad*.2,h+.012,w+dz*rad*.2,2,.78)
      point(u+edge*(dx+dz*width),h+edge*lift,w+edge*(dz-dx*width),2,1.11)
      point(u+edge*dx*1.18,h+edge*(lift+.16),w+edge*dz*1.18,2,1.14)
      point(u+edge*(dx-dz*width),h+edge*lift,w+edge*(dz+dx*width),2,.97)
      if(cup||bell){
        const inner=point(u+edge*dx*.45,h+edge*lift*.21,w+edge*dz*.45,2,.93)
        idx.push(k,k+1,inner,k+1,k+2,inner,k+2,k+3,inner,k+3,k,inner)
      }else idx.push(k,k+1,k+2,k,k+2,k+3)
    }
    for(let j=0;j<ring.length;j++)idx.push(center,ring[j],ring[(j+1)%ring.length])
  }
  if(kind<grassCount){
    const blades=[21,14,12][kind]
    for(let j=0;j<blades;j++){
      const a=j*2.399+.14*r(),d=.44*Math.sqrt(r())
      x=Math.cos(a)*d;z=Math.sin(a)*d
      blade(a-.91+.8*r(),.48+.53*r(),.096+.28*r(),.014+.023*r(),j<6)
    }
    if(kind>0)for(let j=0;j<2;j++){
      const a=j*3.4+.19,c=Math.cos(a),s=Math.sin(a),h=.91+.29*r()
      x=c*.17;z=s*.17
      const u=.159*c,w=.159*s
      stem(u,h,w,1)
      if(kind===1){
        // Two crossed bristled husks, the straw extending past their tips.
        for(let i=0;i<2;i++)spindle(u,h,w,a+i*1.57,.039,.29,.06*c,.06*s,1)
        spindle(u,h,w,a,.007,.355,.084*c,.084*s,1)
      }else{
        for(let i=0;i<4;i++){
          const t=i*2.399+a
          spindle(u*.91,h*(.91+.03*i),w*.91,t+1.57,.028,.061+.043*i,
            .152*Math.cos(t),.152*Math.sin(t),1)
        }
      }
    }
  }else if(kind===7){
    for(let j=0;j<2;j++){
      x=.136*j;z=.11*j
      const h=j?.81:1.11
      stem(.072,h,-.06,4)
      for(let i=0;i<19;i++){
        const a=2.4*i,ratio=i/19,d=.102-.055*ratio
        const t=.57+.45*ratio
        spindle(.072*t,h*t,-.06*t,a+1.571,d*.53,d*1.26,
          d*Math.cos(a),d*Math.sin(a),i>14?3:2)
      }
    }
  }else if(kind===8){
    stem(.071,.78,.118,3)
    for(let j=0;j<6;j++){
      const a=j*2.4,c=Math.cos(a),s=Math.sin(a)
      const u=.071+.095*c,v=.118+.095*s,y=.948+.05*r()
      const k=point(.068,.73,.109,0,.76)
      point(u+s*.012,y,v-c*.012,0,1.02)
      point(u-s*.012,y,v+c*.012,0,1.04);idx.push(k,k+1,k+2)
      bloom(u,y,v,.046,5)
    }
  }else{
    const petals=[10,5,5,6][kind-grassCount],size=[.095,.073,.113,.069][kind-grassCount]
    for(let j=0;j<(kind===5?2:3);j++){
      const a=2.4*j+r(),h=[1.036,.806,.892][j]
      x=j*.104*Math.cos(a);z=j*.112*Math.sin(a)
      const u=.142*Math.cos(a),w=.142*Math.sin(a)
      stem(u,h,w,3)
      bloom(u,h,w,size*(1-.104*j),petals)
    }
  }
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(p,3))
  g.setAttribute('surface',new T.Float32BufferAttribute(surface,4))
  g.setAttribute('pigment',new T.Float32BufferAttribute(tint,3))
  g.setIndex(idx)
  return g
}
