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
let index=1,mode=0,area=0,zoom=1,yaw=-.32,pitch=.88,pending=0,W=0,H=0,focus=new T.Vector3(),mapWidth=0;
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
 function block(x,z,w,h,l,k){
   const start=boxPos.length/3,b=ht(x,z),t=b+h;
   for(let y of [b-.02,t]) for(let [p,q] of [[-1,-1],[1,-1],[1,1],[-1,1]])boxPos.push(x+p*w/2,y,z+q*l/2);
   for(let v of [0,1,4,1,5,4,1,2,5,2,6,5,2,3,6,3,7,6,3,0,7,0,4,7,4,5,7,5,6,7])boxI.push(start+v);
   boxData.push(k);
 }
 for(let [x,z,y,h] of survey.buildings)block(x/1000,z/1000,Math.min(47,14+h*.4)*.001,ex*h*.001,Math.min(54,14+h*.5)*.001,0);
 for(let x of [.86,1.16])block(x,6.2,.106,.028,3.24,1);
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
