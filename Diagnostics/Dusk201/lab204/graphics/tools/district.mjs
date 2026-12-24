// Rebuild with "node graphics/tools/district.mjs". SkyArcWeb is an offline
// authoring dependency only. Its seeded layout is baked, never rerolled on load.
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {deflateSync} from 'node:zlib';
const engine=fileURLToPath(new URL('../../',import.meta.url));
const web=resolve(process.env.SKYARC_WEB || join(engine,'../SkyArcWeb'));
const assets=join(engine,'graphics/assets');
const lib=file=>import(pathToFileURL(join(web,file)));
const T=await lib('node_modules/three/build/three.module.js');
const {groundSource}=await lib('src/ground.js');
const {buildCity}=await lib('src/districts.js');
const {district}=await lib('src/urbanPlan.js');
const {ground}=groundSource(readFileSync(join(web,'assets/terrain.bin')));
const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296};
const light={u:{uTime:{value:0}},material:(vertexShader,fragmentShader,u={},opts)=>new T.ShaderMaterial({vertexShader,fragmentShader,uniforms:u,...opts})};
const blocks=[];
const {city,roofTiles,urban}=buildCity(new T.Scene(),light,null,blocks,ground,random);
const {architecture,roads,strand,venues}=city.userData;

// Conservative 8 m no-spawn mask. Web's own SAT survey covers the curving
// streets, riverbanks, buildings, quays, aprons and planted squares.
const mask=Buffer.alloc(512*1536/8);
for(let j=0;j<1536;j++)for(let i=0;i<512;i++){
  const bit=j*512+i;
  if(urban.excludesVegetation(i*8+4,j*8-5436,7)) mask[bit>>3]|=1<<(bit%8);
}
writeFileSync(join(assets,'district.mask'),mask);
// The planting mask leaves parts of the southern boardwalk unmarked.
const quay=blocks.filter(([x,z])=>x>=950&&x<=2270&&z>=50&&z<=480)
 .map(([x,z,w,d,y,b,c=1,s=0])=>[x,z,w*2,d*2,-Math.atan2(s,c)].map(v=>+v.toFixed(4)));
writeFileSync(join(assets,'quay.json'),JSON.stringify(quay)+'\n');

const batches=[];
const stat={version:JSON.parse(readFileSync(join(web,'package.json'),'utf8')).version,
  plots:architecture.plots, detached:architecture.dwellings, towers:architecture.styleCounts,
  anchors:architecture.anchorCounts, waterfrontParcels:strand.parcels.length, venues:venues.counts,
  roadLengthM:roads.length,bayRoadM:roads.bayRoadM,links:roads.links,junctions:roads.junctions,
  clippedJunctionPatches:roads.trimmedPatches,riverM:roads.riverLength,blocks:blocks.length,
  urbanTrees:urban.length/4, main:{},streetParts:0,traffic:{}, districts:architecture.zones, features:{}};

// Road surfaces are already clipped at intersections. Preserve the tangential
// coordinates in metres and width so paint can bend with the carriageway.
const paved=city.children.find(o=>!o.isInstancedMesh&&o.geometry.attributes.measure).geometry;
const {position,uv,measure,finish}=paved.attributes;
const ribbon=[],ri=[],used=new Map();
let kerbEnd=-1;
for(let j=0;j<paved.index.count;j++){
  const k=paved.index.getX(j), tag=finish.getW(k);
  // Inner kerbs flush with the travel surface are below a pixel from
  // cruising height. Preserve the exposed walls on embankments and bridges.
  if(tag===0&&j>=kerbEnd){
    // A clipped polygon before this quad can contribute an odd number
    // of triangles. Start a pair here, never round the global cursor.
    kerbEnd=j+6;
    const a=paved.index.getX(j), b=paved.index.getX(j+2);
    if(position.getY(a)-ground(position.getX(a),position.getZ(a))<.49 &&
       position.getY(b)-ground(position.getX(b),position.getZ(b))<.49){
       j+=5;
       continue;
    }
  }
  const vertex=[position.getX(k),position.getY(k),position.getZ(k),
    tag<24?0:uv.getX(k),tag<24?0:uv.getY(k),tag<24?0:measure.getX(k),tag];
  const key=vertex.map(v=>Math.round(v*1024)).join(',');
  if(!used.has(key)){used.set(key,ribbon.length/7);ribbon.push(...vertex)}
  ri.push(used.get(key));
}
stat.pavingVertices=ribbon.length/7;
stat.pavingTriangles=ri.length/3;
function shape(g){
  const p=g.attributes.position, unique=new Map(), pos=[],idx=[];
  for(let i=0;i<(g.index?.count??p.count);i++){
    const k=g.index?g.index.getX(i):i;
    const v=[p.getX(k),p.getY(k),p.getZ(k)];
    const id=v.map(x=>Math.round(x*1e6)).join('/');
    if(!unique.has(id)){unique.set(id,pos.length/3);pos.push(...v)}
    idx.push(unique.get(id));
  }
  const b={pos,idx,instances:[]};batches.push(b);return b;
}
function poly(vertices,indices){
  const g=new T.BufferGeometry();
  g.setAttribute('position',new T.Float32BufferAttribute(vertices,3));
  g.setIndex(indices);
  return g;
}
const simplified={
  tank:new T.CylinderGeometry(.5,.5,1,6), drum:new T.CylinderGeometry(.5,.5,1,12),
  taper:new T.CylinderGeometry(.34,.5,1,8), cone:new T.CylinderGeometry(0,.5,1,8),
  flare:new T.CylinderGeometry(.5,.3,1,10),
  vault:new T.CylinderGeometry(.5,.5,1,6,1,false,Math.PI/2,Math.PI).rotateX(Math.PI/2),
  dome:new T.SphereGeometry(.5,8,3,0,Math.PI*2,0,Math.PI/2),
  frond:poly([0,0,0,-.58,.48,.52,0,.71,.44,.58,.48,.52,0,-.42,1.03],
    [0,1,2,0,2,3,2,1,4,2,4,3])
};
const color=v=>Math.max(0,Math.min(255,Math.round(255*Math.sqrt(v))));
function add(b,m,c,finish){
  b.instances.push(m[0],m[1],m[2],m[4],m[5],m[6],m[8],m[9],m[10],m[12],m[13],m[14],
    color(c[0])|(color(c[1])<<8)|(color(c[2])<<16)|(finish<<24));
}
// Only the actual siding, membrane and overlays can be reduced to faces.
// Keep the original occluding volumes for supports and complete buildings.
const sheet=[0,1,2].map(i=>{
  const g=new T.PlaneGeometry(1,1);
  if(i===0)g.rotateY(Math.PI/2);
  if(i===1)g.rotateX(Math.PI/2);
  return shape(g);
});
const skin=new Set([1,5,6,9,11,12,13,21,22,23]);
stat.sheetCount=0;
function pose(o,i,b,mode=o.geometry.attributes.cladding?.getX(i)??0){
  if(b===box&&skin.has(mode)){
    const a=o.instanceMatrix.array.subarray(i*16);
    const d=[0,4,8].map(j=>Math.hypot(a[j],a[j+1],a[j+2]));
    const k=d.indexOf(Math.min(...d));
    if(d[k]<.75&&d[k]*2.48<Math.min(d[(k+1)%3],d[(k+2)%3])){
      b=sheet[k];stat.sheetCount++;
    }
  }
  const m=o.instanceMatrix.array.subarray(i*16);
  let c=o.instanceColor.array.subarray(i*3,i*3+3);
  // Use the Web planner's exact boundaries. Keep windows within a district
  // related, while tinting individual facades by their original parcel.
  if(mode>=1&&mode<=6||mode===12){
    const area=district(m[12],m[14]);
    const tint=materials[area][mode===6||mode===12?1:0];
    const value=.91+.08*Math.sin(m[12]*.337+m[14]*.182);
    c=c.map((channel,j)=>channel*value*tint[j]);
  }
  add(b,m,c,mode);
}
// Wall and roof tints in linear light. Station roofs are copper, the hill
// villages retain fired tiles, and the harbour carries weathered slate.
const materials={
 centre:[[.78,.89,1.03],[.57,.66,.78]], station:[[1.16,.94,.73],[.56,.83,.77]],
 mixed:[[.97,.99,1.03],[.75,.77,.78]], suburb:[[1.07,.99,.91],[.84,.86,.89]],
 hills:[[1.17,1.06,.93],[1.35,.81,.67]], town:[[.89,1.02,1.04],[.65,.79,.89]]
};
let box;
for(const o of city.children){
  if(!o.isInstancedMesh)continue;
  if(o.name.startsWith('City · ')||o.name.startsWith('Headland')){
    const kind=o.name.split(' · ').at(-1);
    const batch=shape(simplified[kind]??o.geometry);
    if(kind==='box')box=batch;
    for(let i=0;i<o.count;i++)pose(o,i,batch);
    stat.main[kind]=o.count;
  }
}
// Select street furniture by its design dimensions, not by tile number.
// This retains matched bases, poles, lanterns and bus-stop glass together.
const dims=new Set([
  [.235,6.34,.235],[5.9,.225,.245],[.74,1.92,.35],[.65,1.85,.088],[1.41,.59,.126],
  [3.08,.208,8.92],[.154,.185,8.96],[.129,3.1,8.89],[2.65,3.06,.119],[.148,3.1,.146],
  [.588,.711,.204],[.788,.184,5.46],[.111,.734,5.44],[.126,3.62,.166],[.138,.844,.91],
  [.451,.836,.45],[.168,9.13,.17],[.168,6.31,.17],[2.78,.192,.215],[.89,.357,.456],
  [.798,.102,.411],[1.25,2.142,.064],[1,.7,3.87],[.91,.44,3.72],[.094,2.72,.096],[.153,.792,.74]
].map(d=>d.map(v=>Math.round(1000*v)).join('/')));
for(const o of roofTiles){
  if(o.userData.range||!o.name.endsWith(' · box'))continue;
  for(let i=0;i<o.count;i++){
    const a=o.instanceMatrix.array.subarray(i*16);
    const k=[0,4,8].map(j=>Math.round(1000*Math.hypot(a[j],a[j+1],a[j+2]))).join('/');
    if(!dims.has(k))continue;
    pose(o,i,box);
    stat.streetParts++;
  }
}
// A small set of architectural profiles: square colonnades with flared
// bases, piers with a deep reveal, and a pitched clerestory. All placements
// come from Web's local joinery frames so they rotate with the exact lot.
function profile(levels){
  const vertices=[],indices=[];
  for(const [j,[y,w,d]] of levels.entries()){
    for(const [x,z] of [[-1,-1],[1,-1],[1,1],[-1,1]])vertices.push(x*w*.5,y,z*d*.5);
    if(j)for(let i=0;i<4;i++){
      const a=4*(j-1)+i,b=4*(j-1)+(i+1)%4;
      indices.push(a,a+4,b,b,a+4,b+4);
    }
  }
  const top=(levels.length-1)*4;
  indices.push(top,top+2,top+1,top,top+3,top+2);
  return shape(poly(vertices,indices));
}
const colonnade=profile([[-.5,.89,.89],[-.36,.51,.51],[.33,.51,.51],[.5,.98,.98]]);
const stepped=profile([[-.5,.94,.85],[.4,.74,.79],[.5,1.,1.]]);
const clerestory=profile([[-.5,.91,.93],[.34,.91,.93],[.49,1.06,1.02]]);
const fan=shape(new T.CylinderGeometry(.5,.5,1,6,1,false));
const dome=shape(simplified.dome);
const count=name=>{stat.features[name]=(stat.features[name]??0)+1};
const localPose=(o,i,b,name,mode)=>{
  pose(o,i,b,mode);
  count(name);
};
const approx=(x,y)=>Math.abs(x-y)<.0005;
for(const o of roofTiles){
  const kind=o.name.split(' · ')[1];
  if(!['pilaster','mullion','arcade','dormer','box','tank','dome','plantRoom'].includes(kind))continue;
  if(o.userData.range&&['box','tank'].includes(kind))continue;
  for(let i=0;i<o.count;i++){
    const m=o.instanceMatrix.array.subarray(i*16);
    const [w,h,d]=[0,4,8].map(j=>Math.hypot(m[j],m[j+1],m[j+2]));
    const mode=o.geometry.attributes.cladding.getX(i);
    const detail=(b,k,finish=mode)=>localPose(o,i,b,k,finish);
    if(kind==='mullion')detail(box,'facadeFins');
    if(kind==='pilaster')detail(stepped,'stonePiers');
    if(kind==='arcade')detail(colonnade,'arcadeColumns');
    if(kind==='dormer')detail(clerestory,'dormers');
    if(kind==='plantRoom'&&o.userData.joinery)detail(box,'stairHousings',14);
    if(kind==='tank'){
      if(mode===17||approx(w,4)&&approx(h,.49))detail(fan,'extractors');
      else if(approx(w,1.65)&&approx(h,.34)||approx(w,.753)&&approx(h,.293))detail(fan,'fountainRings');
    }
    if(kind==='dome'&&o.userData.range===795&&m[13]>40&&mode===0&&w>2)detail(dome,'roofGarden');
    if(kind!=='box')continue;
    if(mode===11)detail(box,'solarPanels');
    else if(approx(h,1.12)&&approx(d,.52)||approx(h,1.14)&&approx(w,.53))detail(box,'roofParapets');
    else if(approx(h,.45)&&approx(d,2.35)||approx(h,.69)&&approx(d,.144))detail(box,'balconies');
    else if(approx(h,.55)&&approx(d,.51)||approx(h,.413)&&approx(d,.473))detail(box,'balconyPlanters');
    else if(approx(h,.45)&&(approx(d,4.1)||approx(d,3.36))||approx(h,.213)&&approx(d,.251))detail(box,'arcadeCanopies');
    else if(approx(w,.305)&&approx(h,.304)&&mode===10)detail(box,'fountainJets',5);
    else if(approx(w,.261)&&approx(h,.62)||approx(w,4.29)&&approx(h,.193)||approx(w,4.28)&&approx(h,.74))detail(box,'parkBenches');
    else if(approx(w,4.18)&&approx(h,.267))detail(box,'porchSteps');
    else if(approx(w,4.23)&&approx(h,.312)||approx(w,.221)&&approx(h,3.14)||approx(w,1.89)&&approx(h,2.9))detail(box,'porches');
    else if(approx(h,3.782)&&approx(w,.265)||approx(h,.267)&&approx(d,2.4)||mode===23)detail(box,'shopfronts');
    else if(approx(h,.23)&&d>8&&m[13]>32)detail(box,'roofWalks');
    else if(mode===18)detail(box,'grandstand');
  }
}
// Surveyed roof landing pads and the municipal football pitch. Use thin
// geometry with explicit height separation; do not place coplanar decals.
function inset(m,x,y,z,w,h,d,c,b=box){
  const basis=new T.Matrix4().fromArray(m);
  const tilt=new T.Quaternion(),scale=new T.Vector3(),p=new T.Vector3();
  basis.decompose(p,tilt,scale);
  const o=new T.Vector3(x,y,z).applyQuaternion(tilt).add(p);
  basis.compose(o,tilt,scale.set(w,h,d));
  add(b,basis.elements,c,0);
}
const stripe=[.94,.928,.829],amber=[.982,.642,.12];
const hoop=shape(new T.RingGeometry(.463,.5,28).rotateX(-Math.PI/2));
for(const o of city.children){
  const channel=o.geometry?.attributes.cladding;
  if(!channel)continue;
  for(let i=0;i<o.count;i++){
    const mode=channel.getX(i);
    if(mode!==15&&mode!==16)continue;
    const m=o.instanceMatrix.array.subarray(i*16);
    const y=Math.hypot(m[4],m[5],m[6])*.5;
    const paint=(x,z,w,d,c,b)=>inset(m,x,y+.084,z,w,.073,d,c,b);
    if(mode===15){
      paint(0,0,16,16,amber,hoop);
      paint(0,0,3.8,1.1,stripe);
      for(const sign of [-1,1])paint(2.45*sign,0,1.1,7.4,stripe);
      count('landingPadMarkings');
    }else{
      paint(0,0,13.6,13.6,stripe,hoop);
      paint(0,0,.19,35.82,stripe);
      for(const sign of [-1,1]){
        paint(36*sign,0,.18,36.18,stripe);
        paint(0,18*sign,71.82,.18,stripe);
        paint(26*sign,0,.18,21,stripe);
        inset(m,36.5*sign,y+2.58,0,.28,.26,7.65,stripe);
        for(const side of [-1,1]){
          paint(31*sign,10.5*side,9.82,.18,stripe);
          inset(m,36.5*sign,y+1.25,3.74*side,.24,2.56,.24,stripe);
        }
      }
      count('playingFields');
    }
  }
}
// Static road population, one representative in every six. The source model's
// length, silhouette, height, lane placement and colour stay intact.
for(const o of city.children){
  if(!o.isInstancedMesh||!o.geometry.attributes.finish)continue;
  o.geometry.computeBoundingBox();
  const {x,y,z}=o.geometry.boundingBox.max;
  const short=y<2.3, q=short?.55:.95;
  const g=new T.BoxGeometry(1,1,1),p=g.attributes.position;
  for(let i=0;i<p.count;i++){
    const high=p.getY(i)>0;
    p.setXYZ(i,x*1.9*p.getX(i)*(high?.91:1),high?y:.03,p.getZ(i)*z*2*(high?q:1));
  }
  const batch=shape(g);
  for(let i=0;i<o.count;i+=6)pose(o,i,batch,29);
  stat.traffic[o.name]=batch.instances.length/13;
}
// Grounded planting. Crown and trunk share one transform at every Web street,
// river walk, park and private garden location.
const rng=random(39849);
const crown=shape(poly([0,1,0, .42,.6,0,0,.66,.37,-.36,.55,0,0,.67,-.39,0,.25,0],
  [0,2,1,0,3,2,0,4,3,0,1,4,5,1,2,5,2,3,5,3,4,5,4,1]));
const trunk=shape(new T.CylinderGeometry(.019,.036,.55,3,1,true).translate(0,.155,0));
for(let i=0;i<urban.length;i+=4){
  const [x,y,z,h]=urban.slice(i,i+4);
  const a=rng()*Math.PI*2,t=rng(),r=h*(.54+rng()*.39),c=Math.cos(a)*r,s=Math.sin(a)*r;
  const m=[c,0,s,0,0,h,0,0,-s,0,c,0,x,y,z];
  add(crown,m,[.02+.064*t,.079+.123*t,.026+.017*rng()],30);
  add(trunk,m,[.147,.094,.061],0);
}
const chunks=[];
function append(ArrayType,v){
  chunks.push(Buffer.from(ArrayType.from(v).buffer));
}
function u32(...v){append(Uint32Array,v)}
let nv=ribbon.length/7,ni=ri.length;
for(const b of batches){
  const count=b.instances.length/13;
  nv+=count*b.pos.length/3;
  ni+=count*b.idx.length;
}
u32(0x43545931,nv,ni,batches.length,ribbon.length/7,ri.length);
append(Float32Array,ribbon);append(Uint32Array,ri);
for(const b of batches){
  const count=b.instances.length/13;
  u32(b.pos.length/3,b.idx.length,count);
  append(Float32Array,b.pos);append(Uint32Array,b.idx);
  const f=new Float32Array(b.instances),bits=new Uint32Array(f.buffer);
  for(let j=12;j<bits.length;j+=13)bits[j]=b.instances[j];
  chunks.push(Buffer.from(f.buffer));
}
const allMain=Object.values(stat.main).reduce((a,b)=>a+b,0);
if(stat.links!==185 || stat.junctions!==383 || stat.plots!==2443 ||
   allMain!==66612 || stat.pavingTriangles!==214309 || stat.features.playingFields!==1 ||
   stat.features.landingPadMarkings!==18 || stat.features.porches!==stat.detached*4)
  throw Error("Web source survey changed. Confirm junctions, frontage and roof fit before rebaking.");
for(const b of batches){
  if(!b.pos.every(Number.isFinite)||!b.instances.every(Number.isFinite)||b.instances.length%13||
    !b.idx.every(i=>i>=0&&i<b.pos.length/3))throw Error("Invalid template or pose");
}
const stream=deflateSync(Buffer.concat(chunks),{level:9});
stat.vertices=nv;stat.triangles=ni/3;stat.bytes=stream.length;
console.log(stat);
writeFileSync(join(assets,'district.bin'),stream);
writeFileSync(join(assets,'district.json'),JSON.stringify(stat,null,2)+'\n');
