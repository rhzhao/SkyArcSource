// Close-range parts are built once per species. The independent random
// stream keeps all the major forks and crown masses fixed across levels.
const tau=Math.PI*2
export function treeDetails(kind,random,point,index,wood){
  const r=random(72091+kind*319),conifer=kind%4<2
  const willow=kind===7,oak=kind===6,larch=kind===5
  function trunk(){
    // Long flutes, short cracks and a flared root collar. Staggering the
    // grooves a little per ring lets the bark curve around the trunk.
    const n=48,rings=30,height=conifer?.973:.794
    const base=conifer?.017:oak?.029:.022
    let previous
    for(let j=0;j<=rings;j++){
      const t=j/rings,y=-.081+(height+.081)*Math.pow(t,1.32)
      const f=Math.max(0,y/height),collar=Math.exp(-Math.abs(y)*13)
      const size=base*(1-.84*f)*(1+collar*.84)
      const offset=.0035*Math.sin(f*6.5)*Math.sin(f*Math.PI)
      let first
      for(let i=0;i<n;i++){
        const a=i*tau/n+.062*Math.sin(t*6+kind)+.037*Math.cos(t*14+i*2)
        const c=Math.cos(a),s=Math.sin(a),flute=.5+Math.sin(i*2.27+.5*Math.sin(j*.83+i))
        const radius=size*(.932+.091*flute+.036*r()+collar*.16*Math.sin(a*7.))
        const u=point(offset+radius*c,y,radius*s,c+.27*s*flute,.03,s-.27*c*flute,
          i/n,f,4,.74+.146*flute+.078*t)
        if(!i)first=u
        if(j){
          const l=previous+i,h=previous+(i+1)%n,v=first+(i+1)%n
          index.push(l,h,u,h,v,u)
        }
      }
      previous=first
    }
    for(let i=0;i<8;i++){
      const a=i*.7854+r()*.33,dx=Math.cos(a),dz=Math.sin(a)
      const twist=.028*(r()-.5),x=.037*dx+twist*dz,z=.037*dz-twist*dx
      const y=.014+.016*r()
      wood(.011*dx,.093,.011*dz,x,y,z,.013,.01,6)
      wood(x,y,z,.079*dx,-.016,.079*dz,.011,.005,6)
      wood(x,y,z,.056*dx-.023*dz,-.014,.056*dz+.023*dx,.007,.002,5)
    }
  }
  // Paired needles or a folded leaf. Broad blades have two planes on
  // either side of the central vein and a pointed outer end.
  function leaf(x,y,z,a,len,lift,w,narrow,tone){
    const c=Math.cos(a),s=Math.sin(a),tilt=w*(r()-.5)*1.6
    function part(t,side,fold,ao){
      return point(x+len*c*t-w*s*side,y+lift*t+tilt*side+fold*w,z+len*s*t+w*c*side,
        c-s*side*.59,.71+.25*fold,s+c*side*.59,.5+side*.44,t,6,ao*tone)
    }
    const root=part(0,0,0,.77)
    if(narrow){
      const width=larch?.61:kind===4?.81:1
      const l=part(.39,-width,-.11,.87),u=part(.47,width,0,1.11)
      const rib=part(.49,0,.29,1.07),tip=part(1,0,.1,1.16)
      index.push(root,l,rib,root,rib,u,l,tip,rib,rib,tip,u)
    }else{
      // Each leaf has its own folded central vein. Vary the outline by
      // species so the maple lobes and willow lance look different up close.
      const edge=kind===2?[.92,.55,1.11,.4]:oak?[.78,1,.65,.82]:
        willow?[.71,.99,.81,.42]:[.97,1,.72,.41]
      let tip=root,left=root,right=root
      for(let i=0;i<4;i++){
        const t=.19+.204*i
        const l=part(t,-edge[i],-.14,.89+.041*i),u=part(t+.031,edge[i],-.21,1.06)
        const vein=part(t+.017,0,.29-.035*i,1.12)
        if(i)index.push(left,l,tip,right,tip,u)
        index.push(tip,l,vein,tip,vein,u)
        left=l;right=u;tip=vein
      }
      const end=part(1,0,.16,1.21)
      index.push(left,end,tip,tip,end,right)
    }
  }
  function cone(x,y,z,size){
    const n=5
    const top=point(x,y,z,0,1,0,.5,1,7,1)
    const end=point(x,y-size,z,0,-1,0,.5,0,7,.72)
    const first=end+1
    for(let i=0;i<n;i++){
      const a=tau*i/n,c=Math.cos(a),s=Math.sin(a)
      const k=point(x+size*.31*c,y-.32*size,z+size*.31*s,c,.2,s,i/n,.69,7,1.21)
      point(x+size*.226*c,y-.76*size,z+size*.226*s,c,-.18,s,i/n,.23,7,.86)
      const b=first+2*((i+1)%n)
      index.push(top,k,b,k,b,k+1,k+1,b,b+1,k+1,b+1,end)
    }
    // Raised scales wind around the fruit in staggered rows.
    for(let j=0;j<13;j++){
      const a=j*2.4,c=Math.cos(a),s=Math.sin(a),t=.2+j*.046
      const r=size*(.29-.10*t)
      const u=x+r*c,v=z+r*s,h=y-size*t
      const k=point(u-size*s*.112,h,v+size*c*.112,c,.31,s,0,1,7,1.03)
      point(u+size*s*.112,h,v-size*c*.112,c,.31,s,1,1,7,.94)
      point(u+size*c*.091,h-size*.16,v+size*s*.091,c,-.23,s,.5,0,7,1.25)
      index.push(k,k+1,k+2)
    }
  }
  function spray(a,y,d,dy){
    const x=Math.cos(a)*d,z=Math.sin(a)*d
    // The bowed spine connects the tree to the very end of the shoot.
    let px=0,py=y,pz=0
    for(let j=1;j<=3;j++){
      const t=j*.31,u=y+dy*t+.056*d*Math.sin(t*Math.PI)
      wood(px,py,pz,x*t,u,z*t,d*(.028-.005*j),d*(.023-.005*j),5)
      px=x*t;py=u;pz=z*t
    }
    for(let j=0;j<4;j++){
      const sign=j%2?1:-1,t=.31+.149*j
      const h=y+t*dy+.051*d*Math.sin(t*Math.PI)
      const angle=a+sign*(.68+.58*r()),width=d*(.22+.15*r())
      const u=x*t+Math.cos(angle)*width,v=z*t+Math.sin(angle)*width
      const y2=h+width*(kind===4?.12:-.36+.27*r())
      wood(x*t,h,z*t,u,y2,v,.011*d,.004*d,3)
      for(let k=0;k<7;k++){
        const ratio=.19+.13*k,length=d*(.075+.083*r())
        const rise=length*((larch?.14:-.26)+r()*.89)
        leaf(x*t+(u-x*t)*ratio,h+(y2-h)*ratio,z*t+(v-z*t)*ratio,
          angle+(k%2?1:-1)*(.39+.92*r()),length,rise,.024*d,true,.82+.34*r())
      }
    }
    if(d>.094&&r()<.58)cone(.87*x,y+dy*.871+.019*d,.87*z,d*(.069+.075*r()))
  }
  function cluster(x,y,z,w,h){
    // The fine twigs emerge from each crown lobe, not from a sphere
    // around the entire tree. This preserves the open spaces between forks.
    for(let j=0;j<13;j++){
      const a=j*2.399+.37*r(),c=Math.cos(a),s=Math.sin(a)
      const v=(j+r())/6.5-1,d=Math.sqrt(1-v*v)
      const dx=c*d*w,dz=s*d*w,dy=v*h
      const mx=x+dx*.877,mz=z+dz*.877,my=y+dy*.877
      wood(x+dx*.47,y+dy*.47,z+dz*.47,mx,my,mz,.0036,.0023,4)
      for(let fork=0;fork<2;fork++){
        const b=a+(fork?.55:-.47),u=dx*.263+Math.cos(b)*w*.105
        const t=dz*.263+Math.sin(b)*w*.105,rise=willow?-.23*h:dy*.24+r()*.023
        wood(mx,my,mz,mx+u,my+rise,mz+t,.0025,.001,3)
        for(let k=0;k<5;k++){
          const f=.3+.17*k,angle=b+(k%2?1:-1)*(.31+.94*r())
          const length=w*(.084+.113*r()),lift=willow?-h*(.146+.138*r()):length*(r()-.31)
          const width=length*(oak?.54:willow?.24:.39)
          leaf(mx+u*f,my+rise*f,mz+t*f,angle,length,lift,width,false,.78+.39*r())
        }
      }
    }
  }
  return {trunk,spray,cluster}
}
