// Road geometry uses the same sampled paths as traffic and both maps.
// The terminal road ends on South Ridge, not at a nearby arbitrary point.
export function bayRoutes(add,near,wharf,ridge,ground){
  const at=(path,x,z)=>near(path,x,z)
  const start=ridge.at(-1)
  const express=add('Airport Parkway',2,[
    [1433,6580],[1433,6260],[1433,5850],[1462,5600],[1660,5170],
    [1960,4710],[2390,4220],[2635,3890],[2670,3720],[2670,3510],[2670,3290],
    [2620,3020],[2380,2290],[2280,1750],[2310,1290],[2342,925],[2365,560],
    [2390,-50],[2390,-524],start
  ],{express:true,dedicated:true})
  for(const p of express){
    const z=p.z
    const smooth=n=>{const t=Math.max(0,Math.min(1,n));return t*t*(3-2*t)}
    // The two shipping channels leave a clear central span. Landings
    // and the island have level crossings instead of a floating viaduct.
    const sea=z>3800&&z<5390?27+14*Math.exp(-(((z-4500)/384)**2)):
      z<3190&&z> -462?26+26*Math.exp(-(((z-725)/712)**2)):0
    const wet=smooth((Math.abs(z-3510)-208)/460)
    p.y=Math.max(p.y,sea*wet+16.66*(1-wet))
  }
  const join=(name,points,options={})=>add(name,1,points,{dedicated:true,...options})
  const curb=join('Terminal loop',[express[0],[1448,6603],[1488,6596],[1499,6494],[1492,6212],
    [1509,6020],[1497,5810],[1477,5760],at(express,1437,5730)])
  for(const z of [6025,6350])join('Concourse '+z,[at(express,1433,z),at(curb,1500,z)])
  const anchorage=join('Marina crescent',[at(express,2670,3304),[2792,3311],[2850,3370],[2868,3520],
    [2844,3672],[2765,3727],at(express,2670,3727)],{bay:'island'})
  const beach=join('Palm drive',[at(express,2670,3338),[2556,3316],[2492,3404],
    [2482,3530],[2520,3660],[2592,3708],at(express,2670,3690)],{bay:'island'})
  join('Spa square',[at(beach,2482,3511),[2588,3502],at(express,2670,3504),at(anchorage,2868,3503)])
  const front=join('Port steps',[wharf.at(-1),[3126,-458],[3292,-389],[3334,-253],
    [3258,-105],[3060,-69],[2930,-83],[2783,-61],[2684,-86],[2680,-170],[2770,-219],
    [2900,-247],[3098,-232],[3218,-248],[3271,-223]],{bay:'seafront'})
  // Join the east end of the inner street to the ramp at the same elevation.
  join('Ferry road',[front.at(-1),at(front,3328,-213)])
  for(const x of [2812,2980,3170]){
    const a=at(front,x,-76),b=at(front,x,-245)
    add('Quay cut '+x,0,[a,[x-10,-150],b],{dedicated:true,bay:'quay'})
  }
  return express
}

// Limit the slope on the two approaches and smooth changes of grade.
// Work both ways so the result is independent of driving direction.
export function fairGrade(path,limit){
  for(let pass=0;pass<2;pass++){
    path.reverse()
    for(let i=1;i<path.length;i++){
      const p=path[i],q=path[i-1]
      p.y=Math.max(p.y,q.y-limit*Math.hypot(q.x-p.x,q.z-p.z))
    }
  }
  for(let i=0;i<7;i++){
    let prev=path[0].y
    for(let j=1;j<path.length-1;j++){
      const h=path[j].y
      path[j].y=Math.max(h,(prev+2*h+path[j+1].y)/4);prev=h
    }
  }
}
