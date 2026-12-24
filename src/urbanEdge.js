// Place little groups of houses, allotments and tree belts beside the outer
// boulevard. A spatial index tests setbacks from the actual bent streets,
// including diagonal branches and the road into each cul-de-sac.
export function neighbourhoods({add:b,fine:s},path,segments,blocks,trees,r){
  const cells=new Map()
  const key=(x,z)=>Math.floor(x/48)*128+Math.floor(z/48)
  for(const [x,z] of segments){
    const k=key(x,z)
    if(!cells.has(k))cells.set(k,[])
    cells.get(k).push({x,z})
  }
  const strips=Array.from({length:111},()=>[])
  for(const edge of segments.boundary){
    const start=Math.floor((Math.min(edge[1],edge[3])+4900)/36)
    const end=Math.floor((Math.max(edge[1],edge[3])+4900)/36)
    for(let j=start;j<=end;j++)strips[j].push(edge)
  }
  function occupied(x,z){
    let inside=false
    for(const [x1,z1,x2,z2] of strips[Math.floor((z+4900)/36)]||[])
      if((z1>z)!==(z2>z)&&x<x1+(z-z1)*(x2-x1)/(z2-z1))inside=!inside
    return inside
  }
  function clear(x,z,radius){
    for(let i=-1;i<=1;i++)for(let j=-1;j<=1;j++){
      const points=cells.get(key(x,z)+128*i+j)
      if(points)for(const p of points)if((x-p.x)**2+(z-p.z)**2<radius**2)return false
    }
    return true
  }
  const tile=[[.574,.181,.083],[.349,.247,.175],[.124,.223,.24],[.551,.274,.198]]
  const cream=[.8,.744,.611],green=[.221,.364,.149],slate=[.263,.306,.311],steel=[.532,.622,.649]
  const built=[],side=[-1,1]
  let houses=0,terraces=0,hedges=0
  for(let i=0;i<path.length-1;i++){
    const p=path[i],q=path[i+1],dx=q.x-p.x,dz=q.z-p.z,l=Math.hypot(dx,dz)
    const c=dz/l,sn=dx/l,yaw=Math.atan2(sn,c)
    for(const k of side){
      if(k===1&&p.x<2530&&[-1840,-2960,-4190].some(z=>Math.abs(z-p.z)<34))continue
      const group=Math.floor(i/17),settled=Math.sin(.52*group+k*4)>.03
      for(const offset of [28,59,92,124]){
        const x=p.x+c*offset*k,z=p.z-sn*offset*k
        const dist=Math.hypot((x-2530)/1600,(z+3000)/2420)
        if(dist>.75||dist<.595)continue
        if(k>0&&offset>28&&dist>.738)continue
        if(occupied(x,z)||!clear(x,z,13))continue
        if(i%3||!settled||!clear(x,z,23)||dist>.744||r()<.15){
          if(r()<.52&&built.every(a=>(a[0]-x)**2+(a[1]-z)**2>255)){
            trees.push(x,22,z,8+14*r());hedges++
          }
          continue
        }
        if(built.some(a=>(a[0]-x)**2+(a[1]-z)**2<555))continue
        built.push([x,z])
        const height=6.3+Math.floor(r()*3)*3.21,w=10+r()*4,d=10+r()*5
        const hue=tile[group%4]
        function local(u,y,v,width,h,depth,color,mode=0,roll=0,detail=false){
          const draw=detail?s:b
          draw(x+u*c+v*sn,y,z-u*sn+v*c,width,h,depth,color,mode,'box',yaw,roll)
        }
        local(0,22.132,0,w+7,.264,d+6,green,9)
        if((group+i)%7===0){
          for(let n=-1;n<=1;n++){
            local(n*4.23,23.164,0,3.92,1.957,13,steel,5)
            local(n*4.23,24.381,0,4.12,.462,13.7,[.367,.569,.577],11,-.125)
          }
          blocks.push([x,z,6.5,6.8,24.5,0,c,sn])
          terraces++
          continue
        }
        local(0,22.25+height*.5,0,w,height,d,cream,3)
        local(0,22.36+height,0,w+.71,.57,d+.78,slate)
        for(const sign of side){
          local(sign*w*.25,22.589+height+w*.056,0,w*.56,.618,d+1.29,hue,12,-sign*.22)
          local(sign*(w*.5+1.38),22.9,0,.967,1.486,d+3,green,9,0,true)
          local(sign*w*.256,24.16,-d*.5-.385,2.21,.325,1.31,hue,0,0,true)
        }
        local(0,22.49+height+w*.109,0,.413,.44,d+1.4,hue)
        local(w*.254,22.88+height+w*.091,2,1.48,2.07,1.38,slate)
        local(0,23.441,-d*.5-.11,1.871,2.59,.276,slate,0,0,true)
        blocks.push([x,z,w*.5,d*.5,22.6+height+w*.11,0,c,sn])
        houses++
      }
    }
  }
  return {houses,terraces,edgeTrees:hedges}
}
