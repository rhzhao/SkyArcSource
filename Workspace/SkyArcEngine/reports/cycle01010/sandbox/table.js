'use strict';
const T=THREE,$=id=>document.getElementById(id),c=$('view'),ctx=c.getContext('2d'),stage=$('stage');
const RAD=Math.PI/180,clamp=(x,a,b)=>Math.min(b,Math.max(a,x)),mix=(a,b,x)=>a+(b-a)*x;
const titles=['白天','黄昏','落日','夜间'];
const notes=[
 '阳光从东南偏东照入，山体受光面大，建筑的影子较短。均衡档会算附近坡面反回来的间接光，以及树冠投影。',
 '太阳移到西北偏北，低角度暖光横穿内海。山脊背面进入阴影，海上还能映出亮天空和岛屿。长影最适合对比两档的阴影边缘。',
 '太阳贴近北偏西的地平线。紫色暮光、山脊遮挡和受光水色分别生效，风浪增强，近岸增加冲洗泡沫与水花。',
 '太阳直射强度归零，没有太阳投影。天空和月光提供轮廓，城灯映在水面。日间地形间接光和树冠阴影在此时停用。'
];
const palettes=[
 ['#94c3d5','#e3ede5',0x12637b,0x69b4b7,0x6b9367,0x4d7962,0x9a927d,0xf3f5ee,0xcdd4cf,0x253b43],
 ['#ab9ca7','#ffdfbe',0x355766,0xa49c89,0xac8c56,0x696b4b,0xb18466,0xffdcbd,0xeabe94,0x45333b],
 ['#614f7e','#f0a19a',0x423a67,0xcd8292,0xa76a60,0x63405c,0xae6d78,0xf6b2b3,0xf39b83,0x251e3d],
 ['#09172b','#244365',0x0e3450,0x27536b,0x234057,0x1c354e,0x3a506b,0x8da9c3,0xffb459,0x101c2a]
];
const world=new T.Scene(),camera=new T.OrthographicCamera(-1,1,1,-1,.01,300),sunLight=new T.DirectionalLight();
world.add(sunLight);
let quality=0,index=1,mode=0,area=0,zoom=1,yaw=-.32,pitch=.88,pending=0,W=0,H=0,focus=new T.Vector3(),mapWidth=0;
let fill,depth,rgba,viewProj=new T.Matrix4();
const skyVectors=survey.looks.map(e=>new T.Vector3(...e.sun).normalize());
const vector=()=>skyVectors[index], project=v=>{let p=v.clone().project(camera);return [(1+p.x)*W/2,(1-p.y)*H/2]};
const decode=s=>Uint8Array.from(atob(s),a=>a.charCodeAt(0));
const rgb=x=>[x>>16&255,x>>8&255,x&255],lerp3=(a,b,t)=>[0,1,2].map(i=>mix(a[i],b[i],t));
const triMaterial=new T.MeshBasicMaterial({vertexColors:true,side:T.DoubleSide});
function geom(pos,ids,colors){
 const g=new T.BufferGeometry();
 g.setAttribute('position',new T.Float32BufferAttribute(pos,3));g.setAttribute('color',new T.Uint8BufferAttribute(colors,3,true));g.setIndex(ids);
 const m=new T.Mesh(g,triMaterial);world.add(m);return m;
}
const maps=survey.tiles.map((d,a)=>{
 const n=d.n,L=n+1,raw=new Int16Array(decode(d.H).buffer),occ=d.occ.map(decode);
 const Z=Float32Array.from(raw,x=>(x>=0?x:-x-1)*.00025),ex=a?1.7:2.25;
 const P=[],I=[],edge=[],edgeI=[],edgeC=[];
 for(let j=0;j<L;j++) for(let i=0;i<L;i++){
  const k=i+j*L;
  P.push(d.x+i*d.step,ex*Z[k],d.z+j*d.step);
  if(i<n&&j<n)I.push(k,k+L,k+1,k+L,k+L+1,k+1);
 }
 for(let dir=0;dir<4;dir++){
  for(let i=0;i<L;i++){
   const v=[i,i*L+n,n*L+n-i,(n-i)*L][dir]*3;
   const q=edge.length/3;
   edge.push(P[v],P[v+1],P[v+2],P[v],-d.step*7,P[v+2]);
   if(i<n) edgeI.push(q,q+1,q+2,q+2,q+1,q+3);
  }
 }
 const terrain=geom(P,I,new Uint8Array(P.length)),sides=geom(edge,edgeI,new Uint8Array(edge.length));
 function ht(x,z){let i=clamp(Math.round((x-d.x)/d.step),0,n),j=clamp(Math.round((z-d.z)/d.step),0,n);return Z[i+j*L]*ex}
 const boxPos=[],boxI=[],boxData=[];
 function block(x,z,w,h,l,k,angle=0){
   const start=boxPos.length/3,b=ht(x,z),t=h,co=Math.cos(angle),si=Math.sin(angle);
   if(t<=b)return;
   for(let y of [b-.02,t]) for(let [p,q] of [[-1,-1],[1,-1],[1,1],[-1,1]])boxPos.push(x+(co*p*w-si*q*l)/2,y,z+(si*p*w+co*q*l)/2);
   for(let v of [0,1,4,1,5,4,1,2,5,2,6,5,2,3,6,3,7,6,3,0,7,0,4,7,4,5,7,5,6,7])boxI.push(start+v);
   boxData.push(k);
 }
 for(let [x,z,y,w,d,angle] of survey.buildings)block(x*.001,z*.001,w*.001,ex*y*.001,d*.001,0,angle);
 for(let x of [.86,1.16])block(x,6.2,.094,ex*.026,3.24,1);
 const blocks=geom(boxPos,boxI,new Uint8Array(boxPos.length));
 return {terrain,sides,blocks,ht,ex,n,Z,raw,occ,step:d.step,boxData};
});
const smooth=(x,a,b)=>{const t=clamp((x-a)/(b-a),0,1);return t*t*(3-2*t)};
function daylight(){
 const m=maps[area],s=vector(),night=index===3,d=survey.looks[index],p=palettes[index],col=p.slice(2).map(rgb);
 const {n,Z,raw,occ,step}=m,L=n+1,shade=index===3?null:occ[index];
 sunLight.position.copy(s).multiplyScalar(80);sunLight.intensity=d.intensity;
 stage.style.background='linear-gradient(165deg,'+p[0]+','+p[1]+')';
 for(let a=0;a<maps.length;a++)for(let name of ['terrain','sides','blocks'])maps[a][name].visible=a===area;
 const dest=m.terrain.geometry.attributes.color.array;
 for(let j=0;j<L;j++) for(let i=0;i<L;i++){
   let k=i+j*L,h=Z[k],wet=raw[k]<0;
   let dx=(Z[k+(i<n?1:0)]-Z[k-(i?1:0)])/(2*step),dz=(Z[k+(j<n?L:0)]-Z[k-(j?L:0)])/(2*step);
   const norm=Math.sqrt(1+dx*dx+dz*dz),dot=(s.y-s.x*dx-s.z*dz)/norm;
   const shadow=shade?shade[k]/255:0;
   const grain=.5+.5*Math.sin(i*.71+j*3.49+Math.sin(i*7.1-j*.65)*5);
   let tint,lux;
   if(wet){
     let rim=0;for(let v of [1,-1,L,-L])if(raw[k+v]>=0)rim+=.14;
     const sheen=.5+.5*Math.sin(i*.13+j*.24+Math.sin(.3*j)+grain*(d.waves?1.1:.32));
     tint=lerp3(col[0],col[1],clamp(.12+rim+.13*sheen+.17*(h>.05),0,.96));
     lux=night?.92:1-.28*shadow;
   }else{
     let stone=lerp3(col[2],col[3],.24+.64*smooth(h,.035,.8)+grain*.12);
     stone=lerp3(stone,col[4],clamp(smooth(h,1.02,1.42)+smooth(norm,1.03,1.38)*.82,0,1));
     tint=lerp3(stone,col[5],smooth(h+.06*grain-.36*(norm-1),1.4,1.86));
     lux=night?.82+.22*dot+.12/norm:(.48+.19/norm+Math.max(0,dot)*(.67+index*.38)+grain*.048)*(1-.38*shadow);
     if(!night&&index>0)tint=lerp3(tint,index===1?[72,75,97]:[64,52,96],.53*shadow+.15*(dot<0));
   }
   for(let t=0;t<3;t++)dest[k*3+t]=clamp(tint[t]*lux,0,255);
 }
 const wall=m.sides.geometry.attributes.color.array;
 for(let i=0;i<wall.length;i++)wall[i]=col[7][i%3]*(Math.floor(i/3)%2?.72:1.1);
 const b=m.blocks.geometry.attributes.color.array;
 m.boxData.forEach((type,k)=>{
   for(let l=0;l<8;l++) for(let u=0;u<3;u++){
    let v=type?(night?[180,203,220]:[133,147,154])[u]:col[6][u];
    b[k*24+l*3+u]=clamp(v*(l>=4?1:.54)*(type?1:night?(.48+.52*(k%3===0)):(.75+.21*((k%7)/6))),0,255);
   }
 });
}
// The scene is built once. No animation or GPU work between input events.
// WebGL may be disabled inside inline viewers. Use the same Three matrices,
// depth and interpolated vertex colours in the Canvas fallback.
let gpu;
try{
 const surface=document.createElement('canvas');
 const gl=surface.getContext('webgl2',{alpha:true,antialias:true});
 if(gl){
   gpu=new T.WebGLRenderer({canvas:surface,context:gl,alpha:true,antialias:true});
   gpu.setClearColor(0x000000,0);
   gpu.outputColorSpace=T.LinearSRGBColorSpace;
   surface.addEventListener('webglcontextlost',()=>{gpu=null;schedule()});
 }
}catch(_){gpu=null}
function raster(mesh){
 const g=mesh.geometry,m=new T.Matrix4().multiplyMatrices(viewProj,mesh.matrixWorld).elements;
 const V=g.attributes.position.array,C=g.attributes.color.array,I=g.index.array;
 const R=g.userData.projected??=new Float32Array(V.length);
 for(let j=0;j<V.length;j+=3){
   let x=V[j],y=V[j+1],z=V[j+2];
   R[j]=(1+m[0]*x+m[4]*y+m[8]*z+m[12])*W/2-.5;
   R[j+1]=(1-m[1]*x-m[5]*y-m[9]*z-m[13])*H/2-.5;
   R[j+2]=m[2]*x+m[6]*y+m[10]*z+m[14];
 }
 for(let t=0;t<I.length;t+=3){
   const i=3*I[t],j=3*I[t+1],k=3*I[t+2];
   const x=R[i],y=R[i+1],x1=R[j],y1=R[j+1],x2=R[k],y2=R[k+1];
   const l=Math.max(0,Math.ceil(Math.min(x,x1,x2))),r=Math.min(W-1,Math.floor(Math.max(x,x1,x2)));
   if(l>r)continue;
   const top=Math.max(0,Math.ceil(Math.min(y,y1,y2))),bot=Math.min(H-1,Math.floor(Math.max(y,y1,y2)));
   if(top>bot)continue;
   const ax=x1-x,ay=y1-y,bx=x2-x,by=y2-y,det=ax*by-bx*ay;
   if(Math.abs(det)<1e-8)continue;
   const ia=by/det,ib=-ay/det,ja=-bx/det,jb=ax/det;
   for(let py=top;py<=bot;py++){
     let a=(l-x)*ia+(py-y)*ja,b=(l-x)*ib+(py-y)*jb,p=py*W+l;
     for(let px=l;px<=r;px++,p++,a+=ia,b+=ib){
       const h=1-a-b;if(a< -1e-6||b< -1e-6||h< -1e-6)continue;
       const z=h*R[i+2]+a*R[j+2]+b*R[k+2];
       if(z>=depth[p])continue;
       depth[p]=z;
       const q=p*4;
       rgba[q]=h*C[i]+a*C[j]+b*C[k];
       rgba[q+1]=h*C[i+1]+a*C[j+1]+b*C[k+1];
       rgba[q+2]=h*C[i+2]+a*C[j+2]+b*C[k+2];
       rgba[q+3]=255;
     }
   }
 }
}
function textAt(text,x,y,side,dx,dy,w,h,tone){
 const tx=x+side*dx,ty=y+dy;
 ctx.font='600 '+(w<490?10:11.5)+'px -apple-system, "PingFang SC",sans-serif';
 const tw=ctx.measureText(text).width+14;
 const left=side===1?tx:tx-tw;
 if(x<4||x>w-4||y<16||y>h-34||left<5||left+tw>w-6||ty<44||ty>h-56)return;
 ctx.lineWidth=1;ctx.strokeStyle='#ffffffe0';ctx.beginPath();ctx.moveTo(x,y);
 ctx.lineTo(tx-side*6,ty);ctx.lineTo(tx,ty);ctx.stroke();
 ctx.fillStyle=tone;ctx.beginPath();ctx.arc(x,y,3.3,0,2*Math.PI);ctx.fill();ctx.stroke();
 ctx.fillStyle='#0b2535d9';ctx.beginPath();ctx.roundRect(left-1,ty-11,tw+2,22,5);ctx.fill();
 ctx.fillStyle='#fff';ctx.textAlign='left';ctx.textBaseline='middle';ctx.fillText(text,left+6,ty+.5);
}
function overlay(){
 const w=stage.clientWidth,h=stage.clientHeight,m=maps[area],small=w<500;
 const screen=v=>{let [x,y]=project(v);return [x*w/W,y*h/H]};
 ctx.save();ctx.scale(W/w,H/h);
 if(index!==3){
   // Show the incoming ray toward the centre of the selected area.
   let [x,y]=screen(focus.clone().add(vector())),dx=x-w/2,dy=y-h/2;
   const r=Math.max(.0001,Math.hypot(dx,dy));dx/=r;dy/=r;
   const d=Math.min((w/2-40)/Math.max(.001,Math.abs(dx)),(h/2-63)/Math.max(.001,Math.abs(dy)),w*.34);
   x=w/2+dx*d;y=h/2+dy*d;
   ctx.save();ctx.translate(x,y);ctx.rotate(Math.atan2(-dy,-dx));
   const glow=ctx.createRadialGradient(0,0,6,0,0,42);
   glow.addColorStop(0,'#ffd069bb');glow.addColorStop(1,'#ffbb4b00');
   ctx.fillStyle=glow;ctx.fillRect(-45,-45,90,90);
   ctx.strokeStyle='#fff2ba';ctx.lineWidth=1.4;ctx.fillStyle='#ffcd69';
   ctx.beginPath();ctx.arc(0,0,9,0,Math.PI*2);ctx.fill();ctx.stroke();
   ctx.beginPath();ctx.arc(0,0,13.5,0,Math.PI*2);ctx.stroke();
   const L=Math.min(75,d*.58);
   ctx.beginPath();ctx.setLineDash([4,4]);ctx.moveTo(17,0);ctx.lineTo(L,0);ctx.stroke();ctx.setLineDash([]);
   ctx.beginPath();ctx.moveTo(L-5,-4);ctx.lineTo(L,0);ctx.lineTo(L-5,4);ctx.stroke();ctx.restore();
 }
 const tags=area?
   [['西港',1.06,-3.55,-1,35,-31],['诺拉湖',2.35,-3.34,1,29,-45],['老城',1.95,-2.79,-1,31,42],['东岸',3.09,-3.02,1,29,31]]:
   [['西峰 3,263 m',-7.12,-3.856,-1,small?22:43,-29],['科维克',2.02,-3.23,1,small?23:42,-23],['机场岛',1.01,6.2,1,small?20:36,24]];
 for(const [name,x,z,side,dx,dy] of tags){
   const [u,v]=screen(new T.Vector3(x,m.ht(x,z),z));
   textAt(name,u,v,side,dx,dy,w,h,'#5ff5cc');
 }
 ctx.restore();
}
function draw(){
 pending=0;
 if(mode||!stage.clientWidth)return;
 const ratio=Math.min(2,Math.max(1.4,window.devicePixelRatio||1));
 const w=Math.round(stage.clientWidth*ratio),h=Math.round(stage.clientHeight*ratio);
 if(w!==W||h!==H||(!gpu&&!fill)){
   W=w;H=h;c.width=W;c.height=H;
   if(gpu)gpu.setSize(W,H,false);
   else {fill=ctx.createImageData(W,H);rgba=fill.data;depth=new Float32Array(W*H)}
 }
 const slope=Math.sin(pitch),span=area?3.84:49.152;
 mapWidth=span*Math.max(1.3,1.41*slope*W/H)/zoom;
 focus.set(...(area?[2.08,.09,-3.02]:[0,.55,0]));
 camera.left=-mapWidth*.5;camera.right=-camera.left;camera.top=mapWidth*.5*H/W;camera.bottom=-camera.top;
 camera.position.set(Math.sin(yaw)*Math.cos(pitch),slope,Math.cos(yaw)*Math.cos(pitch)).multiplyScalar(100).add(focus);
 camera.lookAt(focus);camera.updateProjectionMatrix();camera.updateMatrixWorld();world.updateMatrixWorld();
 viewProj.multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse);
 if(gpu){
   gpu.render(world,camera);ctx.clearRect(0,0,W,H);ctx.drawImage(gpu.domElement,0,0);
 }else{
   depth.fill(Infinity);rgba.fill(0);
   world.traverseVisible(o=>{if(o.isMesh)raster(o)});
   ctx.putImageData(fill,0,0);
 }
 overlay();
 $('dial').setAttribute('transform','rotate('+(-yaw/RAD)+')');
 $('scale').textContent=(area?'主城':'全境')+' · 高度 ×'+maps[area].ex+' · 视宽 '+mapWidth.toFixed(1)+' km';
}
function schedule(){if(!pending&&!mode)pending=requestAnimationFrame(draw)}
function refresh(){
 const s=vector(),night=index===3,p=survey.looks[index];
 const az=(Math.atan2(s.x,-s.z)/RAD+360)%360,el=Math.asin(s.y)/RAD;
 for(let [id,selected] of [['periods',index],['modes',mode],['choices',quality]]){
   Array.from($(id).children).forEach((b,i)=>b.setAttribute('aria-pressed',i===selected));
 }
 $('sun').style.display=night?'none':'';
 $('sun').setAttribute('transform','rotate('+az+')');
 $('bearing').textContent=night?'无直射光':az.toFixed(1)+'° '+['东南偏东','西北偏北','北偏西'][index];
 $('alt').textContent=night?'—':el.toFixed(1)+'°';
 $('power').textContent=p.intensity.toFixed(2);
 $('length').textContent=night?'—':(10/Math.tan(el*RAD)).toFixed(1)+' m';
 $('desc').textContent=notes[index];
 for(const id of ['view','compass','actions'])$(id).toggleAttribute('hidden',!!mode);
 const compare=mode&&quality===3;
 $('stage').classList.toggle('photo-mode',!!mode);
 $('photo').hidden=$('choices').hidden=!mode;
 for(const id of ['old','divider','reveal','rightBadge'])$(id).hidden=!compare;
 const title=titles[index];
 if(mode){
   const id=compare?4:[19,29,33][quality]+index;
   if(compare){
     $('badge').textContent='图 01 · Build 156';
     $('rightBadge').textContent='图 04 · Build 158';
     $('old').alt='图 01 · 黄昏海面调整前';
     $('old').src='data:image/jpeg;base64,'+photos[1];
   }else{
     $('badge').textContent='图 '+id+' · '+title+' · '+['均衡','省电','拖动预览'][quality];
   }
   $('photo').alt='图 '+String(id).padStart(2,'0')+' 科维克 '+title+' 同机位引擎实景';
   $('photo').src='data:image/jpeg;base64,'+photos[id];
   $('help').textContent=compare?'左右拖动分界线 · 对照左下海面与远岛倒影':'固定机位 · 海拔 558 m · 方位 002° · 俯角 19°';
   $('scale').textContent=compare?'黄昏 · 同机位':'Build 158 · Metal';
   $('desc').textContent+=compare?' 图 01 近海出现宽色带，远岛下方几乎只有天光。图 04 保留浅滩和白浪，恢复了岛屿的倒影。':
     [' 均衡开启场景射线和海面平面倒影。',' 省电采用栅格阴影，关闭场景射线和海面平面倒影。',' 拖动使用轻量场景，暂停部分特效。'][quality];
 }else{
   $('badge').textContent=title+' · '+(night?'城市夜光':'太阳入射方向');
   $('help').textContent='拖动旋转 · 双指或滚轮缩放';
   $('full').classList.toggle('selected',!area);$('city').classList.toggle('selected',!!area);
   daylight();world.traverseVisible(o=>{if(o.isMesh)o.geometry.attributes.color.needsUpdate=true});schedule();
 }
}
const home=()=>{pitch=area?.93:.65;yaw=area?-.17:.27;zoom=1;schedule()};
const magnify=x=>{zoom=clamp(zoom*x,.68,5);schedule()};
const turn=(x,y)=>{yaw-=x*.008;pitch=clamp(pitch+y*.006,.18,1.54);schedule()};
Array.from($('periods').children).forEach((b,i)=>b.onclick=()=>{index=i;if(quality===3)quality=0;refresh()});
Array.from($('modes').children).forEach((b,i)=>b.onclick=()=>{mode=i;refresh()});
Array.from($('choices').children).forEach((b,i)=>b.onclick=()=>{quality=i;if(i===3)index=1;refresh()});
$('reveal').oninput=()=>{
 const left=+$('reveal').value;
 $('old').style.clipPath='inset(0 '+(100-left)+'% 0 0)';
 $('divider').style.left=left+'%';
};
$('full').onclick=()=>{area=0;home();refresh()};$('city').onclick=()=>{area=1;home();refresh()};
$('plus').onclick=()=>magnify(1.24);$('minus').onclick=()=>magnify(1/1.24);$('reset').onclick=home;
const points=new Map(),gap=()=>{let [[x,y],[u,v]]=Array.from(points.values());return Math.max(1,Math.hypot(x-u,y-v))};
c.onpointerdown=e=>{if(points.size<2){c.setPointerCapture(e.pointerId);points.set(e.pointerId,[e.clientX,e.clientY])}};
c.onpointermove=e=>{
 const a=points.get(e.pointerId);if(!a)return;
 const d=points.size===2?gap():0;points.set(e.pointerId,[e.clientX,e.clientY]);
 if(d)magnify(gap()/d);else turn(e.clientX-a[0],e.clientY-a[1]);
};
c.onpointerup=c.onpointercancel=c.onlostpointercapture=e=>points.delete(e.pointerId);
c.addEventListener('wheel',e=>{e.preventDefault();magnify(Math.exp(-clamp(e.deltaY,-150,150)*.003))},{passive:false});
c.onkeydown=e=>{
 const keys={ArrowRight:()=>turn(10,0),ArrowLeft:()=>turn(-10,0),ArrowDown:()=>turn(0,10),ArrowUp:()=>turn(0,-10),
  '+':()=>magnify(1.2),'=':()=>magnify(1.2),'-':()=>magnify(1/1.2),Home:home};
 if(keys[e.key]){e.preventDefault();keys[e.key]()}
};
new ResizeObserver(schedule).observe(stage);
home();refresh();
