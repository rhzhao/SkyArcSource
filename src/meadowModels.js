import * as T from 'three'

// A blade keeps its own root offset so the shader can fit an entire tussock
// to a sloping terrain triangle without tilting the stems themselves.
export function meadowModel(flowers,random){
  const p=[],surface=[],idx=[],r=random(flowers?4791:8572)
  let x=0,z=0
  function point(u,v,w,part,light){
    surface.push(x,z,part,light)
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
  function bloom(a,h,rad,count){
    const c=Math.cos(a),s=Math.sin(a),u=.139*c,w=.139*s
    // Two facets share a narrow fold down the stem.
    for(let j=0;j<2;j++){
      const dx=j?.009:0,dz=j?0:.009
      const k=point(-dx,-.12,-dz,0,.51)
      point(dx,-.12,dz,0,.62)
      point(u-dx,h,w-dz,0,1.17)
      point(u+dx,h,w+dz,0,1.07)
      idx.push(k,k+1,k+2,k+2,k+1,k+3)
    }
    for(let j=0;j<3;j++){
      const t=a+j*2.4,v=.175+.171*j
      const k=point(u*v,v*h,w*v,0,.76)
      point(u*v+.086*Math.cos(t+.58),v*h+.12,w*v+.086*Math.sin(t+.58),0,1.14)
      point(u*v+.176*Math.cos(t),v*h+.153,w*v+.176*Math.sin(t),0,1.06)
      idx.push(k,k+1,k+2)
    }
    const center=point(u,h+.028,w,3,1.13)
    const ring=[]
    for(let j=0;j<count;j++){
      const theta=a+Math.PI*2*j/count
      const dx=Math.cos(theta),dz=Math.sin(theta),edge=rad*(.82+r()*.21)
      const lift=.18+.29*Math.sin(2*theta)+.35*dx
      ring.push(point(u+dx*rad*.284,h+.016,w+dz*rad*.284,3,.98))
      const k=point(u+dx*rad*.2,h+.016,w+dz*rad*.2,2,.78)
      point(u+edge*(dx+dz*.31),h+edge*lift,w+edge*(dz-dx*.31),2,1.11)
      point(u+edge*dx*1.18,h+edge*(lift+.16),w+edge*dz*1.18,2,1.14)
      point(u+edge*(dx-dz*.31),h+edge*lift,w+edge*(dz+dx*.31),2,.97)
      idx.push(k,k+1,k+2,k,k+2,k+3)
    }
    for(let j=0;j<ring.length;j++)idx.push(center,ring[j],ring[(j+1)%ring.length])
  }
  if(flowers){
    bloom(2.12,1.03,.095,8)
    x=.175;z=-.087;bloom(-.18,.736,.078,6)
    x=-.129;z=.09;bloom(3.68,.81,.069,5)
  }else{
    for(let j=0;j<19;j++){
      const a=j*2.399+.14*r(),d=.53*Math.sqrt(r())
      x=Math.cos(a)*d;z=Math.sin(a)*d
      blade(a-.91+.8*r(),.48+.53*r(),.096+.28*r(),.014+.024*r(),j<8)
    }
    for(let j=0;j<2;j++){
      const a=j*3.4+.19,c=Math.cos(a),s=Math.sin(a),h=.98+.39*r()
      x=c*.17;z=s*.17
      const k=point(-s*.009,-.09,c*.009,0,.46)
      point(s*.009,-.09,-c*.009,0,.63)
      point(.159*c,h,.159*s,1,1.08)
      point(.129*c-.031*s,h-.146,.129*s+.031*c,1,.82)
      point(.129*c+.031*s,h-.146,.129*s-.031*c,1,1.09)
      point(.19*c,h+.127,.19*s,1,1.26)
      idx.push(k,k+1,k+2,k+3,k+4,k+5)
    }
  }
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(p,3))
  g.setAttribute('surface',new T.Float32BufferAttribute(surface,4))
  g.setIndex(idx)
  return g
}
