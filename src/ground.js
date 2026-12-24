import {littoral} from './littoral.js'
import {shapeCape} from './bayLand.js'
import {carveInlet} from './inlet.js'
import {clamp} from './physics.js'
import {carveLakes,waterLevel} from './lakebeds.js'
export {waterLevel,waterLevelGLSL} from './lakebeds.js'

export function groundSource(bytes) {
  const grid=new Uint16Array(bytes.buffer,bytes.byteOffset,1025*1025).slice()
  carveLakes(grid)
  carveInlet(grid)
  shapeCape(grid)
  const node=(x,z)=>grid[clamp(x,0,1024)+clamp(z,0,1024)*1025]/16-256
  function coarse(x,z) {
    const i=x/32+512,j=z/32+512,a=Math.floor(i),b=Math.floor(j),s=i-a,t=j-b
    const h=node(a+1,b)*s+node(a,b+1)*t
    // Same triangle diagonal as the near terrain patch, including non-grid points.
    return s+t<1?h+(1-s-t)*node(a,b):node(a+1,b)*(1-t)+node(a,b+1)*(1-s)+(s+t-1)*node(a+1,b+1)
  }
  const coast=littoral(node,coarse),ground=coast.ground
  return {node,coast,ground,floor:(x,z)=>Math.max(waterLevel(x,z),ground(x,z))}
}
