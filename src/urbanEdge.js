// Parcel reservations use oriented footprints. A circular distance alone
// leaves unusable gaps in a terrace and cuts corners off longer buildings.
export function footprint(x,z,yaw,w,d){
  const c=Math.cos(yaw),s=Math.sin(yaw)
  const a=w*.5,b=d*.5
  return {x,z,c,s,a,b,dx:Math.abs(c*a)+Math.abs(s*b),dz:Math.abs(s*a)+Math.abs(c*b)}
}
export function overlaps(p,q){
  const x=q.x-p.x,z=q.z-p.z
  if(Math.abs(x)>=p.dx+q.dx||Math.abs(z)>=p.dz+q.dz)return false
  const dot=Math.abs(p.c*q.c+p.s*q.s),cross=Math.abs(p.s*q.c-p.c*q.s)
  return Math.abs(x*p.c-z*p.s)<p.a+dot*q.a+cross*q.b&&
    Math.abs(x*p.s+z*p.c)<p.b+cross*q.a+dot*q.b&&
    Math.abs(x*q.c-z*q.s)<q.a+dot*p.a+cross*p.b&&
    Math.abs(x*q.s+z*q.c)<q.b+cross*p.a+dot*p.b
}
export function survey(plan,segments,blocks){
  const cells=new Map(),snap=v=>Math.floor(v/48)
  function visit(p,fn){
    for(let i=snap(p.x-p.dx);i<=snap(p.x+p.dx);i++)
      for(let j=snap(p.z-p.dz);j<=snap(p.z+p.dz);j++)if(fn(i*4096+j))return true
    return false
  }
  function reserve(p){
    visit(p,k=>{
      if(!cells.has(k))cells.set(k,[])
      cells.get(k).push(p)
    })
  }
  function busy(p){
    return visit(p,k=>{
      const cell=cells.get(k)
      if(cell)for(const q of cell)if(overlaps(p,q))return true
    })
  }
  function strip(x,z,u,v,w){
    reserve(footprint((x+u)/2,(z+v)/2,Math.atan2(u-x,v-z),w,Math.hypot(x-u,z-v)+.83))
  }
  for(const [x,z,u,v,rank] of segments)strip(x,z,u,v,rank===2?24:18)
  for(const [x,z,w,d,,,c=1,s=0] of blocks)reserve(footprint(x,z,Math.atan2(s,c),w*2+3,d*2+3))
  for(const road of [...plan.routes,{path:plan.river}]){
    for(let i=1;i<road.path.length;i++){
      const a=road.path[i-1],p=road.path[i]
      const width=road.width?road.width+[4,6.5,9.5][road.rank]:2*Math.max(a.half,p.half)+34
      strip(a.x,a.z,p.x,p.z,width)
    }
  }
  function excludes(x,z,r=4){
    if(x<580||x>4090||z< -5440||z> -280)return false
    const v=Math.min(7,r)
    return busy({x,z,c:1,s:0,a:v,b:v,dx:v,dz:v})
  }
  excludes.bounds=[580,-5440,4090,-280]
  return {reserve,busy,excludes}
}

// Each building is authored once at its true size. Its street-facing
// frame is shared by render instances, beams and physical collision boxes.
export function layout(fabric,blocks,trees,parking){
  let c=1,s=0,yaw=0,x=0,z=0
  const local=[],poses=[]
  function site(X,Z,angle){
    x=X;z=Z;yaw=angle;c=Math.cos(yaw);s=Math.sin(yaw)
    poses.push({x,z,yaw})
  }
  const X=(u,v)=>x+(u-x)*c+(v-z)*s,Z=(u,v)=>z+(v-z)*c-(u-x)*s
  function part(record){
    return (u,y,v,w,h,d,color,mode,kind,angle=0,roll,pitch)=>
      record(X(u,v),y,Z(u,v),w,h,d,color,mode,kind,yaw+angle,roll,pitch)
  }
  function beam(u,y,v,a,h,b,width,color,mode){
    fabric.beam(X(u,v),y,Z(u,v),X(a,b),h,Z(a,b),width,color,mode)
  }
  function close(){
    for(const [u,v,w,d,top,bottom=0] of local)blocks.push([X(u,v),Z(u,v),w,d,top,bottom,c,s])
    local.length=0
  }
  const urban={push(u,y,v,h){trees.push(X(u,v),y,Z(u,v),h)}}
  const parked={push(car){
    parking.push({...car,x:X(car.x,car.z),z:Z(car.x,car.z),yaw:yaw+car.yaw})
  }}
  return {site,close,poses,blocks:local,urban,parked,beam,add:part(fabric.add),
    fine:part(fabric.fine),fitting:part(fabric.fitting),closeup:part(fabric.closeup)}
}

// Timber and stone cottages in the satellite towns. Roof plates, party
// walls, ridge tiles, recessed porches and garden walls follow the slope.
export function cottage(parts,x,y,z,w,d,h,r,colors){
  const {add:b,fine:s,blocks}=parts
  const wall=colors.wall,roof=colors.roof,cream=[.832,.773,.621],slate=[.195,.225,.242]
  const rise=w*(.153+r()*.127),angle=Math.atan2(rise,w/2),length=Math.hypot(w*.5,rise)
  b(x,y+h*.5,z,w,h,d,wall,3)
  b(x,y+h,z,w+.26,.39,d+.59,cream)
  for(const k of [-1,1]){
    b(x+k*w*.25,y+h+rise*.5+.16,z,length+.89,.35,d+1.21,roof,12,'box',0,-k*angle)
    b(x,y+h+rise*.5,z+k*(d*.5),w,rise,.3,wall,0,'gable',k===1?0:Math.PI)
    s(x+k*(w*.5+.39),y+h-.15,z,.167,.203,d+1.1,slate)
    s(x+k*(w*.5-.15),y+h*.49,z+d*.5+.2,.156,h,.18,slate)
    s(x+k*1.69,y+1.57,z+d*.5+1.84,.221,3.14,.223,cream)
  }
  const sign=r()>.5?1:-1
  const {closeup,fitting}=parts
  fitting(x,y+1.43,z+d*.5+.377,2.12,2.92,.234,cream,0,'porch')
  for(const k of [-1,1]){
    const u=x+k*w*.313
    for(let j=0;j<Math.floor(h/3);j++){
      const yc=y+1.82+j*3.01
      closeup(u,yc,z+d*.5+.056,2.489,1.771,.389,cream,0,'window')
      if(j===0||j===1&&k===sign)
        closeup(u,yc-.85,z+d*.5+.44,2.18,.94,.759,[.309,.497,.172],0,'flowerbox')
      for(const side of [-1,1])
        closeup(x+w*.5*side,yc,z+k*d*.283,1.825,1.963,.29,cream,0,'window',side*Math.PI*.5)
    }
    fitting(x+k*(w*.5+.77),y+.665,z,d+2.18,1.27,.159,slate,0,'baluster',Math.PI*.5)
    s(x+k*(w*.5+.78),y+.272,z,.39,.45,d+2.78,cream)
  }
  b(x,y+h+rise+.225,z,.451,.32,d+1.16,roof)
  b(x+sign*w*.255,y+h+.61*rise+.75,z-d*.194,1.29,rise*.65+1.65,1.42,slate,3)
  s(x,y+1.45,z+d*.5+.14,1.89,2.9,.36,slate)
  s(x,y+3.23,z+d*.5+.92,4.23,.312,2.71,roof,12,'box',0,0,.142)
  s(x,y+.146,z+d*.5+1.01,4.18,.267,2.67,cream)
  if(w>13&&r()>.4){
    s(x-sign*w*.226,y+h+rise*.67+.62,z+d*.222,w*.24,.169,d*.32,[.059,.16,.214],11,'box',0,sign*angle)
  }
  blocks.push([x,z,w*.5,d*.5,y+h+rise+.4])
}
