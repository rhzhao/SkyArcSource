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
  // A descending saddle connects the old Tidal road and the headland.
  // Each lobe has its own beach profile. Preserve the shipping channel,
  // the quay berths and the fixed bridge foundations to the east.
  for(let j=-26;j<=20;j++)for(let i=25;i<=74;i++){
    const x=i*32,z=j*32,n=(j+512)*1025+i+512
    const oval=(u,v,w,d)=>Math.min(w,d)*(Math.hypot((x-u)/w,(z-v)/d)-1)
    const margin=Math.min(oval(1610,-96,537,387),oval(1445,110,237,235),
      oval(1960,92,234,149),oval(1220,-231,192,227),oval(1685,-450,303,360),
      oval(1162,338,63,43),oval(1214,292,71,62),oval(2083,294,63,41))
    const m=margin+10*Math.sin(z/38+x/47)+7*Math.sin(z/57-x/26)+3.5*Math.cos(x/11)
    if(m>160||x>=2304)continue
    const rise=limit((-z-280)/456),a=14.5+36*rise*rise*(3-2*rise)
    const beach=limit((z-66)/155)*limit((x-1210)/210)
    const k=limit((-z-506)/197),land=grid[n]/16-256
    const alt=a-Math.max(0,m+36)*(.39-.193*beach+.04*Math.sin(x/56))
    const strength=limit((160-m)/80)*limit((2304-x)/72)
    const h=land+Math.max(0,alt-land)*strength*strength*(3-2*strength)
    grid[n]=Math.round((256+h+(land-h)*k*k*(3-2*k))*16)
  }
  // Shape the untouched sides of the island into small bays and spits.
  // Leave the bridge corridor, hotel lawns and mainland promenade level.
  for(let j=91;j<=128;j++)for(let i=68;i<=100;i++){
    const x=i*32,z=j*32,n=(j+512)*1025+i+512
    const h=grid[n]/16-256
    if(h>=14||h< -53||Math.abs(x-2670)<104)continue
    const a=Math.atan2(z-3510,x-2670)
    const drift=7.3*Math.cos(a*7+.5)+5.5*Math.sin(a*11)+2.7*Math.sin(x/17+z/21)
    grid[n]=Math.round((256+h+drift*limit((14-h)/12)*limit((53+h)/38))*16)
  }
}
