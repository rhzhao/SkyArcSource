import * as T from 'three'
import {treeDetails} from './forestDetails.js'

// The first four slots preserve the original street and park species.
export const treeSpecies=['spruce','pine','maple','aspen','cedar','larch','oak','willow']
export const radii=[.222,.286,.371,.188,.324,.186,.432,.343]
const tau=Math.PI*2
export function crown(kind,level,random){
  const r=random(4627+kind*379),radius=radii[kind],pine=kind%4<2
  // Generate primary limbs in their own stream. Additional fans and
  // branchlets cannot reshuffle the major forks at a detail transition.
  const skeleton=random(637+kind*357),fringe=random(7702)
  const fine=level===true||level==='branch'
  const cedar=kind===4,larch=kind===5,oak=kind===6,willow=kind===7
  const vertices=[],normal=[],surface=[],index=[]
  const detail=level===true?treeDetails(kind,random,point,index,wood):null
  function point(x,y,z,nx,ny,nz,u,v,row,ao){
    normal.push(nx,ny,nz);surface.push(u,v,row,ao)
    return vertices.push(x,y,z)/3-1
  }
  // Build tapered cylinders between arbitrary branch forks.
  function wood(x,y,z,u,v,w,base,tip,n){
    const axis=new T.Vector3(u-x,v-y,w-z).normalize()
    const side=new T.Vector3().crossVectors(axis,Math.abs(axis.x)<.91?
      new T.Vector3(1,0,0):new T.Vector3(0,1,0)).normalize()
    const up=new T.Vector3().crossVectors(axis,side)
    const start=vertices.length/3
    for(let i=0;i<n;i++){
      const a=tau*i/n,c=Math.cos(a),s=Math.sin(a)
      const nx=side.x*c+up.x*s,ny=side.y*c+up.y*s,nz=side.z*c+up.z*s
      point(x+base*nx,y+base*ny,z+base*nz,nx,ny,nz,i/n,0,4,.69)
      point(u+tip*nx,v+tip*ny,w+tip*nz,nx,ny,nz,i/n,1,4,.94)
      const l=start+2*i,b=start+2*((i+1)%n)
      index.push(l,b,l+1,b,b+1,l+1)
    }
  }
  // Four tilted faces surround a raised midrib. The taper and pitch vary
  // between boughs so the crown has openings both from above and in profile.
  function bough(a,y,d,dy,w){
    const s=Math.sin(a),c=Math.cos(a)
    function pt(t,l,b,h,u,v){
      const x=d*t,z=w*l
      return point(x*c-z*s,y+dy*t+b,x*s+z*c,c-.7*l*s,h,s+.7*l*c,u,v,2,.57+t*.61)
    }
    const base=pt(-.08,0,0,.25,.5,0),left=pt(.51,-1,-w*.32,.35,0,.57)
    const top=pt(.49,0,d*.108,1.46,.5,.53),right=pt(.53,1,-w*.29,.38,1,.57)
    const end=pt(1,0,d*.053,.64,.5,1)
    index.push(base,left,top,top,left,end,base,top,right,right,top,end)
  }
  // A pitched lateral fan grows from the bough's midrib, with different
  // lift on the two sides. The far geometry keeps the dominant limb.
  function fan(a,y,d,dy,t,side){
    const c=Math.cos(a),s=Math.sin(a)
    const x=d*c*t,z=d*s*t,h=y+dy*t+.056*d*Math.sin(Math.PI*t)
    const b=a+side*(.63+.24*Math.sin(47*y+a))
    const u=Math.cos(b),v=Math.sin(b),length=d*(.67-.34*t)
    const lift=length*(cedar?.15:larch?.07:-.26)
    function part(f,q,fold){
      const width=length*(larch?.24:.42)*q
      const nx=u-v*q,nz=v+u*q
      return point(x+length*u*f-width*v,h+lift*f+length*fold,z+length*v*f+width*u,
        nx,.54+.45*f,nz,.5+.5*q,f,2,.73+.49*f)
    }
    const root=part(0,0,0),left=part(.52,-1,-.13)
    const rib=part(.6,0,.1),right=part(.48,1,-.09),end=part(1,0,.08)
    index.push(root,left,rib,root,rib,right,left,end,rib,right,rib,end)
  }
  function lobe(x,y,z,w,h,low=false){
    if(!low)detail?.cluster(x,y,z,w,h)
    const n=low?6:fine?12:7,row=low?5:3
    const top=point(x+.09*w,y+h,z,0,1,0,.5,1,row,1.2)
    const bottom=point(x,y-h,z,0,-1,0,.5,0,row,.58)
    // Three latitudes keep the silhouette round in oblique views, even
    // when the outer leaf sprays disappear at the medium detail level.
    const rings=low?[[-.38,.84],[.43,.9]]:[[-.61,.72],[0,1],[.64,.78]]
    const strips=[]
    for(const [e,rad] of rings){
      const line=[]
      for(let j=0;j<=n;j++){
        const a=tau*j/n+.24*e,c=Math.cos(a),s=Math.sin(a)
        const delta=.12*Math.sin(a*3+x*37+y*25+e)+.055*Math.cos(a*5+z*42)
        const d=rad*(1+delta)
        const t=e+.102*Math.sin(a*2+y*19+e)
        const i=point(x+w*(c*d+.11*e),y+h*t,z+w*s*d,c*rad,t,s*rad,
          j/n,.5+.45*t,row,.865+.295*t+.098*Math.cos(a*2))
        if(j){
          const lower=strips.at(-1)
          if(lower)index.push(lower[j-1],line[j-1],i,lower[j-1],i,lower[j])
          else index.push(bottom,line[j-1],i)
          if(e===rings[rings.length-1][0])index.push(top,i,line[j-1])
        }
        line.push(i)
      }
      strips.push(line)
    }
    if(fine&&!low){
      for(let j=0;j<n;j++){
        const a=tau*(j+.39*r())/n,c=Math.cos(a),s=Math.sin(a)
        // Leaf sprays lean out from the edge of the solid crown.
        const extension=.76+.27*r(),lift=h*(r()-.47)*.83
        const half=w*(.45+.48*r()),dx=x+w*c*extension,dz=z+w*s*extension
        const tilt=.11+.46*r(),length=.48+.34*r()
        const first=vertices.length/3
        for(const [u,v] of [[-1,-1],[1,-1],[1,1],[-1,1]]){
          point(dx+half*s*u-w*c*v*tilt,y+lift+h*length*v,dz-half*c*u-w*s*v*tilt,
            c+s*u*.48,.35+.51*v,s-c*u*.48,.5+.5*u,.5+.5*v,2,.97+v*.12)
        }
        index.push(first,first+1,first+2,first,first+2,first+3)
      }
    }
  }
  // Drooping willow shoots carry fringes on both sides of their twig.
  // A second bend breaks up the long vertical silhouette of the curtain.
  function pendant(x,y,z,a,len){
    const c=Math.cos(a),s=Math.sin(a),w=fine?.023:.041
    let previous
    for(let j=0;j<=3;j++){
      const t=j/3,d=.071*Math.sin(1.67*t),u=x+d*c,v=z+d*s
      const k=point(u+s*w,y-t*len,v-c*w,c,.27,s,0,1-t,2,.92+t*.24)
      point(u-s*w,y-t*len,v+c*w,c,.31,s,1,1-t,2,.85+t*.26)
      if(j){
        index.push(previous,k,previous+1,previous+1,k,k+1)
        const delta=d-.071*Math.sin(1.67*(t-1/3))
        if(detail)wood(u-delta*c,y-(t-1/3)*len,v-delta*s,u,y-t*len,v,
          .0019-.0003*j,.0016-.0003*j,3)
      }
      previous=k
    }
  }
  if(detail)detail.trunk()
  else wood(0,-.09,0,0,pine?.975:.795,0,pine?.017:oak?.029:.022,.004,fine?8:5)
  if(pine){
    const base=kind===0?.167:cedar?.219:larch?.275:.294
    const levels=kind===0?15:larch?14:11
    for(let i=0;i<levels;i++){
      const t=i/levels,y=base+(.97-base)*t
      const n=9
      for(let j=0;j<n;j++){
        const a=tau*j/n+i*2.29+.32*skeleton(),height=y+.072*(skeleton()-.41)
        const d=radius*(.67+.46*skeleton())*Math.pow(1-t,kind===0?.74:cedar?.42:.55)*
          (cedar&&i%2?.74:1)
        const dy=cedar?.033+.022*skeleton():larch?.016+.041*skeleton():
          (kind===0?-.048:.006)+.070*(t+skeleton()-.52)
        if(!fine&&(i*3+j)%4===1)continue
        bough(a,height,d,dy,d*(larch?.39:fine?.59:.73))
        detail?.spray(a,height,d,dy)
        if(i<levels-2&&(fine||j%4===0)){
          const side=(i+j)%2?1:-1
          fan(a,height,d,dy,.48,side)
          if(fine)fan(a,height,d,dy,.65,-side)
        }
        // Secondary whorls tilt down so that a low pass sees a dense
        // mass of needles instead of a stack of flat rings.
        if(fine&&j%2===1)bough(a+.29,height+.009,d*.85,dy-(cedar?.032:.061),d*.35)
        if(fine?i<5&&j%2===0:i<3&&j%3===0){
          const x=Math.cos(a)*d,z=Math.sin(a)*d
          wood(0,height,0,x*.81,height+dy*.78,z*.81,.007,.002,3)
          if(j===2||j===6){
            wood(x*.47,height+dy*.45,z*.47,x*.71-z*.27,height+dy-.046,
              z*.71+x*.27,.004,.0014,3)
            bough(a+.28,height-.008,d*.78,dy-.04,d*.21)
          }
        }
      }
    }
    for(let j=0;j<4;j++)bough(j*1.571,.869,.039,.129,.023)
  }else{
    const upright=kind===3
    for(let j=0;j<10;j++){
      const a=j*2.4,s=Math.sin(a),c=Math.cos(a),t=j/10
      const d=radius*(.41+.23*skeleton())*(1-.46*t*t)*(oak?1.14:willow?1.12:1)
      const y=willow?.572+.256*t:oak?.378+.371*t:
        (upright?.343:.455)+(upright?.537:.375)*t
      const x=d*c,z=d*s
      if(fine){
        const b=y-.143,w=.55*x,u=.55*z
        wood(0,b,0,w,y-.089,u,.011,.007,4)
        wood(w,y-.089,u,x,y,z,.007,.0025,3)
        wood(w,y-.089,u,x*.85-.051*s,y-.034,z*.85+.051*c,.005,.002,3)
        // Opposed outer forks and smaller secondary leaf clumps form a
        // broken canopy silhouette when flying obliquely past the tree.
        const span=radius*(oak?.33:.29)
        for(const side of [-1,1]){
          const ex=1.15*x-side*s*span,ez=1.15*z+side*c*span
          const ey=y+(willow?-.104:side*.089)
          wood(x,y,z,ex,ey,ez,.0048,.0018,3)
          const cap=span*.71
          const first=vertices.length/3
          for(const [u,v] of [[-1,-1],[1,-1],[1,1],[-1,1]]){
            point(ex+cap*(s*u-c*v*.52),ey+.85*cap*v,ez-cap*(c*u+s*v*.52),
              c+s*u,.54+.46*v,s-c*u,.5+.5*u,.5+.5*v,2,.99+v*.13)
          }
          index.push(first,first+1,first+2,first,first+2,first+3)
        }
      }else wood(0,y-.136,0,x,y,z,.012,.0038,3)
      lobe(x,y,z,radius*(.4+.17*skeleton()),upright?.136:oak?.193:.154)
      if(willow){
        for(let l=0;l<7;l++){
          const b=a+(l+.15*fringe())*2.48/7-1.24
          const drop=Math.min(y-.091,.296+.31*fringe())
          if(fine||l%2===0)pendant(x+Math.cos(b)*radius*.36,y,z+Math.sin(b)*radius*.36,b,drop)
        }
      }
    }
    lobe(0,.86,0,radius*(oak?.62:.48),.14)
  }
  if(fine){
    // Buttress roots widen the foot of the trunk. Small broken branches
    // interrupt its bare lower section before the living wood starts.
    for(let j=0;j<6;j++){
      const a=tau*j/6+.25*r(),c=Math.cos(a),s=Math.sin(a)
      const root=.04+.054*r()
      wood(c*.006,.062+.054*r(),s*.006,c*root,-.026,s*root,.014,.004,4)
      if(j%2===0){
        const y=.076+.022*j+.022*r()
        wood(0,y,0,c*.034,y+.016+r()*.027,s*.034,.0046,.0021,4)
      }
    }
    // Low, overlapping hummocks are embedded far enough to follow slopes.
    for(let i=0;i<3;i++){
      const a=i*2.4,d=.065+r()*.082
      lobe(Math.cos(a)*d,-.008,Math.sin(a)*d,.053+.05*r(),.101+.058*r(),true)
    }
  }
  const g=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(vertices,3))
  g.setAttribute('normal',new T.Float32BufferAttribute(normal,3))
  g.setAttribute('surface',new T.Float32BufferAttribute(surface,4))
  g.setIndex(index)
  return g
}
