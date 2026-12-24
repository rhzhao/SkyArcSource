import * as T from 'three'
import {swellGLSL} from './swells.js'

// The shore is the zero line of the *triangles* used for the ground mesh.
// Bilinear fetches invent a curved crossing when opposite corners differ.
// Decode exact nodes, including at the seams and the diagonal s+t=1.
export const bottomGLSL=`
float bedNode(ivec2 k){
  vec2 bytes=floor(texelFetch(uTerrain,clamp(k,ivec2(0),ivec2(1024)),0).rg*255.+.5);
  return dot(bytes,vec2(16.,.0625))-256.;
}
float seaBed(vec2 xz){
  if(max(abs(xz.x),abs(xz.y))>16384.)return -200.;
  vec2 cell=xz/32.+512.,uv=fract(cell);
  ivec2 i=ivec2(floor(cell));
  float hs=bedNode(i+ivec2(1,0)),ht=bedNode(i+ivec2(0,1));
  bool bottom=uv.x+uv.y<=1.;
  float h=bedNode(bottom?i:i+ivec2(1));
  vec2 f=bottom?uv:1.-uv.yx;
  return h+dot(f,vec2(hs,ht)-h);
}
`
// A steep bank can span several metres of depth in a single wave cell.
// A calm dry vertex alone leaves its wet neighbour free to lift the shore.
// Check all six connected grid edges so every triangle touching a bank is
// flat. The depth bound is checked against all three basins in seas70.
export const shoreEdges=[[1,0],[-1,0],[0,1],[0,-1],[1,-1],[-1,1]]
export const shoreLimit=20
export const shoreGuardGLSL=`
float shoreGuard(vec2 q,float level,float depth,float spacing){
  if(depth<=0.)return 0.;
  if(depth>=${shoreLimit}.)return 1.;
  float shallow=depth;
  ${shoreEdges.map(([x,z])=>'shallow=min(shallow,level-seaBed(q+spacing*vec2('+x+'.,'+z+'.)));').join('\n  ')}
  return smoothstep(.04,.81,shallow);
}
`
// The mesh shifts by whole cells, preserving the exact sample positions in
// every shared cell. The last ring is flat, spanning the distant ocean.
export function seaGrid(){
  const n=512,step=4,g=new T.PlaneGeometry(n*step,n*step,n,n).rotateX(-Math.PI/2)
  const p=g.attributes.position
  for(let i=0;i<p.count;i++){
    const x=p.getX(i),z=p.getZ(i)
    p.setXYZ(i,Math.abs(x)===1024?x*52:x,0,Math.abs(z)===1024?z*52:z)
  }
  return g
}
export const oceanVertex='uniform float uTime; uniform sampler2D uTerrain;\n'+swellGLSL+bottomGLSL+shoreGuardGLSL+`
varying vec3 vP;
void main(){
  vec2 q=position.xz+4.*floor(cameraPosition.xz*.25);
  float depth=-seaBed(q);
  float amp=swellWeight(q)*smoothstep(1.45,12.,depth);
  if(amp>0.)amp*=shoreGuard(q,0.,depth,4.);
  vP=vec3(q.x,amp*seaHeight(q,uTime),q.y);
  gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
