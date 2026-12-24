// Two engineered shorelines built into the shared height field. The same
// triangles define the GPU shore, ground contact, forest exclusions and chart.
export function shapeCape(grid){
  const limit=t=>Math.min(1,Math.max(0,t))
  function terrace(x0,z0,rx,rz,altitude,land){
    for(let i=Math.floor((x0-rx-180)/32);i<=(x0+rx+180)/32;i++)
      for(let j=Math.floor((z0-rz-180)/32);j<=(z0+rz+180)/32;j++){
        const x=i*32,z=j*32,n=(j+512)*1025+i+512
        const a=(x-x0)/rx,b=(z-z0)/rz
        const r=Math.hypot(Math.max(0,Math.abs(a)-.64)*rx,Math.max(0,Math.abs(b)-.6)*rz)
        const m=r-.36*Math.min(rx,rz)+7*Math.sin(x/53+z/31)+4*Math.cos(z/17)
        const base=grid[n]/16-256
        const border=land?Math.max(m, -326-z):m
        if(border>138)continue
        const shore=altitude-Math.max(0,border)*(.29+.058*Math.sin(x/47))
        const v=limit((138-border)/72)
        let h=base+(Math.max(base,shore)-base)*v*v*(3-2*v)
        if(land&&h>altitude){
          // Build a smooth ramp *up* to the older cliff town, never flatten
          // the town itself. A vehicle road follows the contour obliquely.
          const k=limit((z+424)/164)*limit((x-2510)/90)*limit((3520-x)/125)
          h+=(altitude-h)*k*k*(3-2*k)
        }
        grid[n]=Math.round((256+h)*16)
      }
  }
  terrace(2670,3510,258,344,16,false)
  terrace(3050,-158,585,208,12,true)
}
