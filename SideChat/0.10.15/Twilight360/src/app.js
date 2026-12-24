import {WebGLRenderer,WebGLRenderTarget,Scene,PlaneGeometry,ShaderMaterial,Mesh,OrthographicCamera,DataTexture,RGBAFormat,UnsignedByteType,Vector3,Vector2,CanvasTexture,RepeatWrapping,LinearFilter,LinearMipmapLinearFilter,ClampToEdgeWrapping} from './three.module.min.js'
import sphere from './sphere.glsl'
import view from './view.glsl'
const el=id=>document.getElementById(id)
const rad=Math.PI/180, clip=(x,a,b)=>Math.max(a,Math.min(x,b))
const canvas=el('look'), box=el('stage')
let seed=672
function rand(){seed=(Math.imul(1664525,seed)+1013904223)>>>0;return seed/4294967296}
function townTexture(){
 const c=document.createElement('canvas');c.width=8192;c.height=768
 const g=c.getContext('2d')
 for(let k=0;k<3;k++){
  let x=0
  while(x<c.width){
   let w=Math.round(11+rand()*(28+10*k))
   let a=(x-4096)/600
   let core=Math.exp(-a*a*.88)*.86+.30*Math.exp(-Math.pow(a-1.3,2)*1.9)
   let h=Math.round(17+rand()*66+(58+rand()*297)*core)
   h=Math.round(h*(1.04-.212*k))
   if(k===0&&Math.abs(x-4140)<53)h=321
   const tint=Math.round((2-k)*15+rand()*12)
   g.fillStyle='rgb('+(12+tint)+','+(14+tint)+','+(30+tint*1.30)+')'
   g.fillRect(x,768-h,w,h)
   if(rand()<.74)g.fillRect(x+w*.2,761-h,w*.5,9)
   if(rand()<.28)g.fillRect(x+w*.68,738-h,1,32)
   g.fillStyle='rgba(232,160,201,.145)';g.fillRect(x,768-h,w*.27,h)
   for(let y=768-h+6;y<765;y+=8){
     g.fillStyle='rgba(6,14,39,.27)';g.fillRect(x+1,y,w-2,3)
     for(let j=3;j<w-3;j+=5)if(rand()<.12){
       g.fillStyle='rgba(255,204,152,'+(.12+.56*rand())+')'
       g.fillRect(x+j,y,2,3)
     }
   }
   x+=w+Math.round(rand()*4)
  }
  if(k===0){
   g.fillStyle='#483b59';g.beginPath();g.moveTo(4111,768);g.lineTo(4132,264);g.lineTo(4180,264);g.lineTo(4205,768);g.fill();
   g.fillStyle='#756080';g.beginPath();g.moveTo(4155,264);g.lineTo(4179,264);g.lineTo(4190,680);g.fill()
   g.fillStyle='#392b46';g.fillRect(4146,249,21,16);g.fillRect(4155,144,2,125)
   for(let j=0;j<4;j++){g.fillStyle='#ef8888';g.fillRect(4154,150+j*25,4,3)}
  }
 }
 let texture=new CanvasTexture(c);texture.wrapS=RepeatWrapping;return texture
}
function noiseTexture(){
 const bytes=new Uint8Array(512*512*4); for(let i=0;i<bytes.length;i++)bytes[i]=rand()*256
 let map=new DataTexture(bytes,512,512,RGBAFormat,UnsignedByteType)
 map.wrapS=map.wrapT=RepeatWrapping;map.magFilter=map.minFilter=LinearFilter;map.needsUpdate=true;return map
}
const pres=[
 {az:0,p:5,s:-2.7,c:57,h:9,f:69,text:'海上余晖'},
 {az:0,p:10,s:-11,c:26,h:6,f:76,text:'极光山湖'},
 {az:0,p:14,s:-.9,c:68,h:10,f:73,text:'城上云列'}
]
let yaw=0,pitch=5,fov=68,env=0,running=false,elapsed=0,rotating=false,dirty=true,skyDirty=true,raf=0,last=0,skyStamp=-1
const renderer=new WebGLRenderer({canvas,alpha:false,antialias:false,preserveDrawingBuffer:true,powerPreference:'high-performance'})
renderer.debug.onShaderError=(gl,program,vs,fs)=>{let s=gl.getProgramInfoLog(program)+' '+gl.getShaderInfoLog(fs)+' '+gl.getShaderInfoLog(vs);console.error(s);el('err').hidden=false;el('err').innerText=s}
let mapW=window.innerWidth<610?2048:4096
mapW=Math.min(renderer.capabilities.maxTextureSize,mapW)
const skyTarget=new WebGLRenderTarget(mapW,mapW/4,{minFilter:LinearMipmapLinearFilter,magFilter:LinearFilter,generateMipmaps:true,wrapS:RepeatWrapping,wrapT:ClampToEdgeWrapping,depthBuffer:false})
const uniforms={}
for(let [key,value] of Object.entries({uNoise:noiseTexture(),uTown:townTexture(),uSky:skyTarget.texture,uPan:0,uScene:0,uSun:-2.7,uTime:0,uCloud:.6,uHaze:.12,uRatio:new Vector2(),uRight:new Vector3(),uUp:new Vector3(),uLook:new Vector3(),uPixel:.001})){
 uniforms[key]={value}
}
let lens=new OrthographicCamera(-1,1,1,-1,0,1)
let geom=new PlaneGeometry(2,2)
function pass(shader){
 let scene=new Scene()
 let material=new ShaderMaterial({vertexShader:'varying vec2 coord; void main(){coord=uv;gl_Position=vec4(position.xy,0.,1.);}',fragmentShader:shader,depthTest:false,depthWrite:false,uniforms})
 let mesh=new Mesh(geom,material);mesh.frustumCulled=false;scene.add(mesh);return scene
}
const atmosphere=pass(sphere), panorama=pass(view)
let width,height,aspect
function resize(){
 const rect=box.getBoundingClientRect()
 let d=Math.min(window.devicePixelRatio||1.5,1.9,Math.sqrt(2900000/(rect.width*rect.height)))
 width=Math.max(1,Math.floor(rect.width*d));height=Math.max(1,Math.floor(rect.height*d))
 if(width!==canvas.width||height!==canvas.height)renderer.setSize(width,height,false)
 aspect=width/height
 request()
}
function render(){
 if(skyDirty){
  uniforms.uTime.value=elapsed;renderer.setRenderTarget(skyTarget)
  renderer.render(atmosphere,lens);renderer.setRenderTarget(null)
  skyDirty=false;skyStamp=elapsed
 }
 const a=yaw*rad, b=pitch*rad
 const v=Math.tan(fov*rad*.5)
 uniforms.uLook.value.set(Math.sin(a)*Math.cos(b),Math.sin(b),-Math.cos(a)*Math.cos(b))
 uniforms.uRight.value.set(Math.cos(a),0,Math.sin(a))
 uniforms.uUp.value.crossVectors(uniforms.uRight.value,uniforms.uLook.value)
 uniforms.uRatio.value.set(v*aspect,v)
 uniforms.uPixel.value=2*v/height
 uniforms.uTime.value=elapsed
 renderer.render(panorama,lens)
 dirty=false
 const rel=((yaw%360)+360)%360, ang=Math.round(Math.min(rel,360-rel))
 el('read').textContent=(Math.abs(pitch)>75?'天顶 / 水面'.split(' / ')[pitch<0?1:0]:ang<24?'向日':ang>156?'背日':'侧向')+'　'+ang+'°'
 el('pitch').textContent='俯仰 '+signed(pitch,0)
 el('dial').style.transform='rotate('+(-yaw)+'deg)'
 document.querySelectorAll('[data-angle]').forEach(e=>e.setAttribute('aria-pressed',Math.abs(pitch)<74&&Math.abs(((+e.dataset.angle-yaw)%360+540)%360-180)<2))
 el('zen').setAttribute('aria-pressed',pitch>85)
 el('stage').dataset.ready='true'
}
function frame(t){
 raf=0
 if(last&&t-last>0){
  let dt=Math.min(.32,(t-last)/1000)
  if(running){
   elapsed+=dt;uniforms.uTime.value=elapsed;dirty=true
   if(elapsed-skyStamp>.16)skyDirty=true
   let s=Number(el('sun').value)
   if(s<=-12)pause();else if(Math.floor(elapsed*5)!==Math.floor((elapsed-dt)*5)){
    el('sun').value=Math.max(-12,4.7-Math.floor(elapsed*5)/10).toFixed(1);controls()
   }
  }
  if(rotating){yaw+=dt*8;dirty=true}
 }
 last=t
 if(dirty)render()
 if(running||rotating)request()
}
function request(sky=false){
 dirty=true;skyDirty=skyDirty||sky
 if(!raf)raf=requestAnimationFrame(frame)
}
function signed(n,places){return (Number(n)>0?'+':'')+Number(n).toFixed(places)+'°'}
function controls(){
 for(let [id,key] of [['sun','uSun'],['cloud','uCloud'],['haze','uHaze']]){
  const e=el(id),s=Number(e.value)
  uniforms[key].value=id==='sun'?s:s/100
  el(id+'Value').textContent=id==='sun'?signed(s,1):s+'%'
  e.style.setProperty('--pct',(s-e.min)/(e.max-e.min)*100+'%')
 }
 const sun=uniforms.uSun.value
 el('phase').textContent=env===1&&sun<-6?'极光夜色':sun>=.1?'落日前':sun>=-.9?'地平线附近':sun>=-6?'日落后余晖':'深暮光'
 document.querySelectorAll('[data-sun]').forEach(q=>q.setAttribute('aria-pressed',Math.abs(+q.dataset.sun-sun)<.06))
 request(true)
}
function pause(){running=false;el('play').textContent='播放日落';el('play').setAttribute('aria-pressed','false')}
function stopTurn(){rotating=false;el('turn').textContent='环视';el('turn').setAttribute('aria-pressed','false')}
function preset(i){
 pause();stopTurn()
 const m=pres[i];env=i;elapsed=0;yaw=m.az;pitch=m.p;fov=m.f
 uniforms.uScene.value=i
 for(let [id,num] of [['sun',m.s],['cloud',m.c],['haze',m.h]])el(id).value=num
 document.querySelectorAll('[data-mode]').forEach(q=>q.setAttribute('aria-pressed',+q.dataset.mode===i))
 el('tag').textContent=i===1?'独立极光层 · 暗夜显现':'天空与水面同步'
 controls()
}
function face(a,b=8){stopTurn();yaw=a;pitch=b;request()}
document.querySelectorAll('[data-mode]').forEach(q=>q.onclick=()=>preset(+q.dataset.mode))
document.querySelectorAll('[data-angle]').forEach(q=>q.onclick=()=>face(+q.dataset.angle))
document.querySelectorAll('[data-sun]').forEach(q=>q.onclick=()=>{pause();el('sun').value=q.dataset.sun;controls()})
for(let id of ['sun','cloud','haze'])el(id).oninput=()=>{if(id==='sun')pause();controls()}
el('zen').onclick=()=>face(yaw,90)
el('play').onclick=()=>{
 if(running){pause();return}
 el('sun').value=4.7;last=0;elapsed=0;controls()
 running=true;el('play').textContent='暂停日落';el('play').setAttribute('aria-pressed','true');request()
}
el('turn').onclick=()=>{rotating=!rotating;last=0;el('turn').textContent=rotating?'停转':'环视';el('turn').setAttribute('aria-pressed',rotating);request()}
el('reset').onclick=()=>preset(env)
el('clean').onclick=()=>{box.classList.toggle('clean');el('clean').textContent=box.classList.contains('clean')?'显示':'净景'}
el('full').onclick=()=>{if(document.fullscreenElement)document.exitFullscreen();else if(box.requestFullscreen)box.requestFullscreen().catch(()=>box.classList.toggle('large'));else box.classList.toggle('large')}
const touch=new Map()
let gap=0
const distance=()=>{const [a,b]=[...touch.values()];return Math.hypot(a.x-b.x,a.y-b.y)}
canvas.onpointerdown=e=>{stopTurn();canvas.setPointerCapture(e.pointerId);touch.set(e.pointerId,{x:e.clientX,y:e.clientY});if(touch.size===2)gap=distance()}
canvas.onpointermove=e=>{
 if(!touch.has(e.pointerId))return
 const old=touch.get(e.pointerId);touch.set(e.pointerId,{x:e.clientX,y:e.clientY})
 if(touch.size===2){let d=distance();if(d>2&&gap>2)fov=clip(fov*gap/d,26,98);gap=d}
 else{let v=fov/box.clientHeight;yaw-=(e.clientX-old.x)*v;pitch=clip(pitch+(e.clientY-old.y)*v,-90,90)}
 request()
}
canvas.onlostpointercapture=canvas.onpointercancel=canvas.onpointerup=e=>touch.delete(e.pointerId)
canvas.addEventListener('wheel',e=>{e.preventDefault();fov=clip(fov+e.deltaY*.038,26,98);request()},{passive:false})
canvas.onkeydown=e=>{
 if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','-','Home'].includes(e.key))return
 e.preventDefault();stopTurn()
 if(e.key==='Home')preset(env)
 if(e.key==='ArrowLeft')yaw-=6
 if(e.key==='ArrowRight')yaw+=6
 if(e.key==='ArrowUp')pitch+=5
 if(e.key==='ArrowDown')pitch-=5
 if(e.key==='+')fov-=4
 if(e.key==='-')fov+=4
 pitch=clip(pitch,-90,90);fov=clip(fov,26,98);request()
}
el('save').onclick=()=>{
 try{
 render();const sz=Math.min(renderer.capabilities.maxTextureSize,4096)
 uniforms.uPixel.value=2*Math.PI/sz
 uniforms.uPan.value=1;renderer.setSize(sz,sz/2,false);renderer.render(panorama,lens)
 const a=document.createElement('a');a.download='0'+(env+1)+'-SkyArc-sun'+signed(el('sun').value,1).slice(0,-1)+'deg-360.png'
 a.href=canvas.toDataURL('image/png');a.click()
 } finally {uniforms.uPan.value=0;resize();render()}
}
canvas.addEventListener('webglcontextrestored',()=>{skyDirty=true;request(true)})
document.addEventListener('visibilitychange',()=>{last=0})
new ResizeObserver(resize).observe(box)
preset(0);resize();render()
/*TEST*/
