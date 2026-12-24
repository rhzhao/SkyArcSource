import * as T from 'three'
async function data(file,json=false){
 const r=await fetch(file+'.gz')
 if(!r.ok)throw Error(file)
 // The LAN server decodes gzip via HTTP. Also allow a plain static server.
 let buf=await r.arrayBuffer()
 if(new DataView(buf).getUint16(0)===0x1f8b)
  buf=await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).arrayBuffer()
 return json?JSON.parse(new TextDecoder().decode(buf)):buf
}
let base
// The same indexed panel stream as the native renderer, split by catalogue item.
export async function source(a){
 const read=await sourceBody(a)
 if(!a.hd)return read
 const buf=await data(a.id+'.hd'),v=new DataView(buf),offsets=[]
 for(let i=0;i<buf.byteLength;){
  offsets.push(i)
  i+=16+16*v.getUint32(i,true)+4*v.getUint32(i+4,true)
 }
 if(offsets.length!==a.models)throw Error('立面数量不匹配')
 return (i,native=false)=>{
  const body=read(i,native)
  if(a.dual&&!native)return body
  const start=offsets[i],n=v.getUint32(start,true),count=v.getUint32(start+4,true)
  if(!n)return body
  const before=v.getUint32(start+8,true),panes=v.getUint32(start+12,true)
  if(before*3!==body.idx.length)throw Error('主体面数与立面编号不一致')
  const raw=new Float32Array(buf,start+16,n*4),bytes=new Uint8Array(buf,start+16,n*16)
  const first=body.mode.length,p=new Float32Array((first+n)*3),c=new Float32Array(p.length)
  const mode=new Float32Array(first+n),idx=new Uint32Array(body.idx.length+count)
  p.set(body.p);c.set(body.c);mode.set(body.mode);idx.set(body.idx)
  for(let j=0;j<n;j++){
   mode[first+j]=bytes[j*16+15]
   for(let t=0;t<3;t++){
    p[3*(first+j)+t]=raw[j*4+t];c[3*(first+j)+t]=(bytes[j*16+12+t]/255)**2.2
   }
  }
  const ids=new Uint32Array(buf,start+16+n*16,count)
  for(let j=0;j<count;j++)idx[body.idx.length+j]=ids[j]+first
  return {p,c,idx,mode,before,panes,label:body.label}
 }
}
async function sourceBody(a){
 if(a.kind==='city'){
  const [components,[lots,extra]]=await Promise.all([base??=data('components.json',true),data(a.id+'.city',true)])
  return (i,native=false)=>({...assemble(native?lots[i][2]:lots[i][0],components,extra),label:lots[i][1]})
 }
 const bin=await data(a.id+'.mesh'),v=new DataView(bin),offsets=[]
 for(let off=0;off<bin.byteLength;){
  offsets.push(off)
  off+=8+16*v.getUint32(off,true)+4*v.getUint32(off+4,true)
 }
 return i=>{
  const start=offsets[i],n=v.getUint32(start,true),count=v.getUint32(start+4,true)
  const raw=new Float32Array(bin,start+8,n*4),bytes=new Uint8Array(bin,start+8,n*16)
  const p=new Float32Array(n*3),c=new Float32Array(n*3)
  for(let j=0;j<n;j++)for(let t=0;t<3;t++){
   p[3*j+t]=raw[j*4+t];c[3*j+t]=(bytes[j*16+12+t]/255)**2.2
  }
  const mode=new Float32Array(n)
  for(let j=0;j<n;j++)mode[j]=bytes[j*16+15]
  return {p,c,idx:new Uint32Array(bin,start+8+n*16,count),mode}
 }
}
function assemble(parts,kit,extra){
 let n=0,f=0
 for(const [k] of parts){const q=kit[k]||extra[k];n+=q[0].length;f+=q[1].length}
 const p=new Float32Array(n),c=new Float32Array(n),idx=new Uint32Array(f),mode=new Float32Array(n/3)
 let v=0,u=0
 for(const m of parts){
  const [q,t,finish,tone]=kit[m[0]]||extra[m[0]],first=v/3
  for(let j=0;j<t.length;j++)idx[u++]=t[j]+first
  for(let j=0;j<q.length;j+=3){
   let x=q[j],y=q[j+1],z=q[j+2],b=j/3*4
   mode[v/3]=m[16]
   for(let l=0;l<3;l++){
    p[v]=x*m[1+l]+y*m[4+l]+z*m[7+l]+m[10+l]
    c[v++]=(finish&&finish[b+3]>=.5?1:m[13+l])*(finish?finish[b+l]:1)*(tone?tone[j/3]:1)
   }
  }
 }
 return {p,c,idx,mode}
}
const vertexShader='attribute vec3 paint;attribute float surface;varying vec3 pos,col;varying float finish;void main(){col=paint;finish=surface;pos=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}'
const fragmentShader=[
 'varying vec3 pos,col; varying float finish;uniform bool inspectPanes;',
 'void main(){',
 'vec3 N=normalize(cross(dFdx(pos),dFdy(pos)));vec3 V=normalize(cameraPosition-pos);',
 'vec3 c=col;float gloss=0.0;',
 'if(finish>0.5&&finish<4.5&&abs(N.y)<0.3){',
 'vec2 uv=vec2(dot(pos.xz,normalize(vec2(N.z,-N.x)))/2.45,pos.y/3.55);',
 'vec2 v=abs(fract(uv)-0.5);vec2 g=1.0-smoothstep(vec2(finish<1.5?.46:finish<2.5?.48:.27,finish<1.5?.47:.32),vec2(finish<1.5?.47:finish<2.5?.49:.30,finish<1.5?.48:.35),v);',
 'gloss=g.x*g.y*(1.-smoothstep(.25,.75,max(fwidth(uv.x),fwidth(uv.y))));',
 'c=mix(c,vec3(.048,.128,.16)+.19*c,gloss*.91);}',
 'if(abs(finish-5.)<.1)gloss=1.;',
 'vec3 L=normalize(vec3(-.55,.94,.46));float sun=max(0.,dot(N,L));',
 'vec3 illumination=mix(vec3(.32,.36,.43),vec3(.77,.87,.98),.5+.5*N.y)+sun*vec3(.82,.74,.61);',
 'float spec=pow(max(0.,dot(normalize(V+L),N)),28.);',
 'float sky=smoothstep(-.32,.59,reflect(-V,N).y);',
 'vec3 shade=c*illumination+(.03+.14*gloss)*spec+gloss*vec3(.115,.17,.205)*sky;',
 'bool pane=abs(finish-32.)<.25;',
 'if(pane){',
 'vec3 ray=reflect(-V,N);float F=.055+.945*pow(1.-clamp(abs(dot(V,N)),0.,1.),5.);',
 'float ridge=.045+.06*sin(ray.x*16.+ray.z*7.)+.019*cos(ray.z*45.);',
 'vec3 env=mix(mix(vec3(.039,.091,.135),vec3(.253,.376,.446),smoothstep(-.74,-.02,ray.y)),mix(vec3(.89,.93,.96),vec3(.12,.34,.67),smoothstep(.0,.73,ray.y)),smoothstep(ridge-.018,ridge+.018,ray.y));',
 'vec2 land=ray.xz/max(.14,-ray.y);float band=.5+.5*sin(land.x*11.+land.y*4.);',
 'env*=1.+.26*(band-.5)*(1.-smoothstep(-.42,.04,ray.y));',
 'float sunDisk=pow(clamp(dot(ray,L),0.,1.),550.);',
 'shade=mix(.49*c,env,.47+.5*F)+vec3(1.,.92,.8)*sunDisk;',
 'vec2 wall=vec2(dot(pos.xz,normalize(N.zx*vec2(1.,-1.)+vec2(.00001))),pos.y);',
 'vec2 uv=wall/vec2(2.55,3.35),fw=clamp(fwidth(uv),.003,.49);',
 'vec2 mullion=(1.-smoothstep(vec2(.009),vec2(.009)+.61*fw,abs(fract(uv)-.5)))*(1.-smoothstep(vec2(.055),vec2(.24),fw));',
 'shade=mix(shade,vec3(.026,.039,.051),max(mullion.x,mullion.y)*.67);',
 '}',
 'if(inspectPanes)shade=pane?vec3(.003,1.12,1.49):vec3(.068,.086,.109)*(.24+sun)+.067*shade;',
 'gl_FragColor=vec4(shade/(1.+.25*shade),1.);',
 '#include <colorspace_fragment>','}'].join('\n')
export function viewer(canvas){
 const renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true,preserveDrawingBuffer:true})
 const scene=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.01,1000)
 const material=new T.ShaderMaterial({vertexShader,fragmentShader,side:T.DoubleSide,uniforms:{inspectPanes:{value:false}}})
 let object,sz,az,el,zoom,initial
 function render(){
  if(!object)return
  const w=canvas.width,h=canvas.height,r=w/h
  const d=new T.Vector3(Math.sin(az)*Math.cos(el),Math.sin(el),Math.cos(az)*Math.cos(el))
  const width=Math.abs(Math.cos(az))*sz.x+Math.abs(Math.sin(az))*sz.z
  const height=Math.cos(el)*sz.y+Math.abs(Math.sin(el))*(Math.abs(Math.sin(az))*sz.x+Math.abs(Math.cos(az))*sz.z)
  const span=Math.max(width/r,height,.001)*.568/zoom
  camera.left=-span*r;camera.right=span*r;camera.top=span;camera.bottom=-span
  camera.far=sz.length()*5;camera.near=.0001*sz.length()
  camera.position.copy(d.multiplyScalar(2*sz.length()))
  camera.lookAt(0,0,0);camera.updateProjectionMatrix()
  renderer.render(scene,camera)
 }
 function resize(w,h){renderer.setSize(w,h,false);render()}
 function reset(){az=initial[0];el=initial[1];zoom=1;render()}
 function clear(){if(object){object.geometry.dispose();scene.remove(object);object=null}}
 function show(a,{p,c,idx,mode}){
  clear()
  const g=new T.BufferGeometry()
  for(const [key,d,size] of [['position',p,3],['paint',c,3],['surface',mode,1]])g.setAttribute(key,new T.BufferAttribute(d,size))
  g.setIndex(new T.BufferAttribute(idx,1));g.center()
  sz=g.boundingBox.getSize(new T.Vector3())
  object=new T.Mesh(g,material);scene.add(object)
  let angle=sz.z>sz.x?1.03:.61
  if(a.cat==='航空器')angle=2.2
  if(a.key.startsWith('car-')){
   // Account for the original lane orientation using the longer horizontal axis.
   let x=0,z=0,q=0
   for(let i=0;i<p.length;i+=3){x+=p[i]*p[i];z+=p[i+2]*p[i+2];q+=p[i]*p[i+2]}
   angle=.5*Math.atan2(2*q,z-x)+1.01
  }
  initial=[angle,sz.y<.11*Math.max(sz.z,sz.x)?.83:a.tree!=null?.18:.37]
  reset()
  const palette=new Map()
  for(let i=0;i<c.length;i+=3){
   let color='#'
   for(let j=i;j<i+3;j++)color+=Math.round(Math.min(1,Math.max(0,c[j]))**(1/2.2)*255).toString(16).padStart(2,'0')
   palette.set(color,(palette.get(color)||0)+1)
  }
  return {dimensions:sz.toArray(),triangles:idx.length/3,colors:[...palette].sort((a,b)=>b[1]-a[1]).slice(0,8).map(v=>v[0])}
 }
 function scale(f){if(!object)return;zoom=Math.min(8,Math.max(.48,zoom*f));render()}
 const down=new Map(),dist=()=>{const [a,b]=[...down.values()];return Math.hypot(a.x-b.x,a.y-b.y)}
 canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);down.set(e.pointerId,e)}
 canvas.onpointermove=e=>{
  if(!object||!down.has(e.pointerId))return
  const p=down.get(e.pointerId),len=down.size===2?dist():0
  down.set(e.pointerId,e)
  if(len>0){scale(dist()/len);return}
  az-=(e.x-p.x)*.012;el=Math.min(1.56,Math.max(-1.56,el+(e.y-p.y)*.012));render()
 }
 canvas.onlostpointercapture=canvas.onpointerup=canvas.onpointercancel=e=>down.delete(e.pointerId)
 canvas.onwheel=e=>{e.preventDefault();scale(Math.exp(-e.deltaY*.002))}
 return {show,clear,resize,reset,scale,glass(on){material.uniforms.inspectPanes.value=on;render()},plan(){el=1.569;az=0;zoom=1;render()}}
}

