// The tidal arm is an actual cut in the world height field. All terrain
// meshes, shore shaders, boats and terrain probes read the same nodes.
export function inletZ(x){
  const t=(x-768)/526
  return -2504+56*Math.sin(t*5.34)-35*Math.sin(t*8.1)+t*109
}
export function carveInlet(grid){
  for(let x=704;x<1440;x+=32){
    const z0=inletZ(Math.min(1296,x))
    for(let z=-2816;z< -2112;z+=32){
      const k=512+x/32+1025*(512+z/32)
      const d=Math.hypot(z-z0,Math.max(x-1296,0))
      const r=49+16*Math.cos((x-786)/46)+Math.max(0,927-x)*.29
      const bank=Math.min(1,Math.max(0,(d-r)/74))
      const bed=-13.3+1.76*Math.cos(z*.076+x*.008)+bank*bank*67
      grid[k]=Math.min(grid[k],Math.round(16*(256+bed)))
    }
  }
}
