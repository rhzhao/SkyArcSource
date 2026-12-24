import {readFileSync as read,writeFileSync as write} from 'node:fs'
import {createRequire} from 'node:module'
import {resolve,basename} from 'node:path'
import {runInThisContext} from 'node:vm'
const web=resolve(process.env.SKYARC_WEB||'../SkyArcWeb'),esbuild=createRequire(resolve(web,'package.json'))('esbuild')
const draft='.local/catalog/', out='reports/096/catalog/'
const sites=[]
globalThis.begin=(x,z,key)=>{const s={x,z,key,parts:[]};sites.push(s);return globalThis.active=s}
globalThis.active=null
function inject(src,file){
 const replace=(a,b)=>{if(!src.includes(a))throw Error(a);src=src.replace(a,b)}
 switch(file){
 case 'urbanEdge.js':
 replace('function site(X,Z,angle){','$&begin(X,Z,"parcel");')
 replace('function close(){','$&globalThis.active=null;')
 break
 case 'urbanMaterial.js':
 replace('batch.parts.push',';(batch.tags??=[]).push(globalThis.active);batch.parts.push')
 replace('{kind,tile,parts} of batches','{kind,tile,parts,tags} of batches')
 replace('mesh.name=(tile?', 'mesh.userData.tags=tags;mesh.name=(tile?')
 break
 case 'districts.js':
 replace('const promenade=esplanade','begin(0,0,"promenade");const promenade=esplanade')
 replace('waterworks(buffers','begin(0,0,"lock");waterworks(buffers')
 replace('const link=viaduct','begin(0,0,"viaduct");const link=viaduct')
 replace('const parts=layout','globalThis.active=null;const parts=layout')
 replace('site(x,z,yaw)\n      b(x,22.28','site(x,z,yaw);globalThis.active.key="anchor-"+id;\n      b(x,22.28')
 replace('const pavedDepth','globalThis.active.key="house-"+Math.round((height-5.9)/3.2);const pavedDepth')
 replace('towers.building(x,y,z','globalThis.active.key="tower-"+style;towers.building(x,y,z')
 break
 case 'strand.js': replace('tenement(W,D,floors,style)','globalThis.active.key="strand-"+style;$&');break
 case 'strandFair.js':replace('open(x,deck,z,yaw,w,d,ground(x,z),finish)','$&;globalThis.active.key="fair-"+name');break
 case 'esplanade.js':
 replace('const facade=[sand','const parent=globalThis.active;begin(x,z,"bay-"+(stories<=3&&idx%3?"gable":"flat"));const facade=[sand')
 replace('blocks.push([x,z,w*.5','globalThis.active=parent;blocks.push([x,z,w*.5')
 replace('const width=[19.2','begin(0,0,"promenade");const width=[19.2')
 replace('// The asymmetrical','begin(0,0,"span");// The asymmetrical')
 break
 case 'waterworks.js':replace('// Natural spring','begin(0,0,"spring");// Natural spring');break
 case 'seaPier.js':
 replace('parts.site(0,0,0)','$&;globalThis.active.key="pier"')
 replace('const color=stalls','const parent=globalThis.active;begin(u,z,"pier-shop").parent=parent;const color=stalls')
 replace('counts.shops++','globalThis.active=parent;counts.shops++')
 replace('// Circular open-air','const parent=globalThis.active;begin(0,0,"pier-hall").parent=parent;// Circular open-air')
 replace('function cafe(u,y,z,color){','$&const parent=globalThis.active;begin(u,z,"pier-cafe").parent=parent;')
 replace('\n  }\n  parts.site','\n globalThis.active=parent;\n  }\n  parts.site')
 break
 case 'surfClub.js':
 replace('parts.site(x,z,.0036*(1870-x))','$&;globalThis.active.key=watch?"watch":"surf"')
 replace('const hull=colors','const parent=globalThis.active;begin(u,v,"kayak");const hull=colors')
 replace('stats.kayaks++','globalThis.active=parent;stats.kayaks++')
 break
 case 'beachfront.js':
 replace('parts.site(0,0,0)','$&;globalThis.active.key="beach"')
 for(const [begin,end,coords,k] of [['const dx=scale','counts.palms++','x,z','sand-palm'],['const color=shades','counts.cabins++','X,Z','sand-shop'],['for(let n=0;n<4;n++){','counts.groves++','x,z','grove'],['const col=shades','counts.umbrellas++','X,Z','sunbed']]){
 replace(begin,'const parent=globalThis.active;begin('+coords+',"'+k+'");'+begin)
 replace(end,'globalThis.active=parent;'+end)
 }
 replace('const x=1188','begin(1188,340,"beacon");const x=1188')
 break
 case 'urbanPaving.js':
 replace('quads.push(q)','q.parcel=globalThis.active;quads.push(q)')
 replace('function emit(piece,q){','$&const first=idx.length;')
 replace('\n  }\n  function draw(city','\n (q.parcel.pave??=[]).push([first,idx.length]);\n  }\n  function draw(city')
 break
 case 'bayPlaces.js':
 replace('parts.site(x,z,yaw)','$&;globalThis.active.key="venue-"+id.replace(/ [\\d-].*$/,"")')
 for(const name of ['palm','umbrella','stall','guesthouse','shop','hall','belfry','poolDeck','sport']){
   const start=src.indexOf('{',src.indexOf('function '+name+'(')),end=src.indexOf('\n  }',start)
   if(start<0||end<0)throw Error(name)
   src=src.slice(0,start+1)+'const parent=globalThis.active;begin(0,0,"detail-'+name+'").parent=parent;try{'+src.slice(start+1,end)+'}finally{globalThis.active=parent}'+src.slice(end)
 }
 replace('counts.yachts++','const parent=globalThis.active;begin(0,0,"detail-yacht").parent=parent;counts.yachts++')
 const end=src.indexOf('\n    }',src.indexOf('counts.yachts++'))
 src=src.slice(0,end)+'\n      globalThis.active=parent;'+src.slice(end)
 break
 case 'urbanRoads.js':
 replace('canal(river)','begin(0,0,"river");canal(river)')
 replace('stats.length+=road.length','const mid=path[Math.floor(path.length/2)];const parcel=begin(mid.x,mid.z,bridge?"bridge":"street-"+rank);parcel.label=road.name;stats.length+=road.length')
 replace('const foundation=y-ground','globalThis.active=parcel;const foundation=y-ground')
 replace('fit(u.x,p.y+.041','begin(u.x,u.z,"road-drain");fit(u.x,p.y+.041')
 replace('ribbon(path,width','globalThis.active=parcel;ribbon(path,width')
 src=src.replace(/(furnishings?\(fabric,p,[^\n;]+|furniture\(fabric,p,road,i,-side\));stats/g,'begin(p.x,p.z,"road");$1;globalThis.active=null;stats')
 replace('function furnishings({fine:s},p,side,road,style){','$&globalThis.active.key="road-"+style;')
 replace('if(planter){','globalThis.active.key=planter?"road-planter":i%3===1?"road-bench":"road-banner";if(planter){')
 break
 }
 return src
}
const code=await esbuild.build({stdin:{contents:"import * as T from 'three';import {groundSource} from './ground.js';import {buildCity} from './districts.js';globalThis.lib={T,groundSource,buildCity}",resolveDir:resolve(web,'src')},format:'iife',bundle:true,write:false,plugins:[{name:'inventory',setup(b){b.onLoad({filter:/\/src\/[^/]+\.js$/},a=>({contents:inject(read(a.path,'utf8'),basename(a.path))}))}}]})
runInThisContext(code.outputFiles[0].text)
const {T,groundSource,buildCity}=globalThis.lib
const {ground}=groundSource(read(resolve(web,'assets/terrain.bin')))
const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const light={u:{uTime:{value:0}},material:(v,f,u={},opts)=>new T.ShaderMaterial({vertexShader:v,fragmentShader:f,uniforms:u,...opts})}
const {city,roofTiles,urban}=buildCity(new T.Scene(),light,null,[],ground,random)
const shapes={},groups={},round=x=>Math.round(x*1000)/1000
function shape(key,g,fitting=false){
 if(shapes[key])return
 const {position:p,finish:f}=g.attributes
 shapes[key]=[Array.from(p.array,round),g.index?Array.from(g.index.array):Array.from({length:p.count},(_,i)=>i),f&&Array.from(f.array,round),fitting&&g.attributes.uv?Array.from({length:p.count},(_,i)=>round(g.attributes.uv.getX(i))):null]
}
const other={}
const pavement=city.children.find(o=>o.geometry?.attributes.measure).geometry
const {position,finish}=pavement.attributes
for(const s of sites)if(s.pave){
 const p=[],c=[],idx=[],map=new Map()
 for(const [a,b] of s.pave)for(let j=a;j<b;j++){
  const i=pavement.index.getX(j)
  if(!map.has(i)){
   map.set(i,map.size)
   for(let k=0;k<3;k++)p.push(round(position.array[i*3+k]))
   c.push(...Array.from(finish.array.subarray(i*4,i*4+3),round),1)
  }
  idx.push(map.get(i))
 }
 if(idx.length){
 const id='pave-'+sites.indexOf(s)
 shapes[id]=[p,idx,c]
 s.parts.push([id,1,0,0,0,1,0,0,0,1,0,0,0,1,1,1,0])
 }
}
for(const o of new Set([...city.children,...roofTiles])){
 if(!o.isInstancedMesh)continue
 const tags=o.userData.tags,traffic=!!o.geometry.attributes.finish,ride=o.name.includes('Headland')
 const fitting=!!o.material.defines?.FITTINGS
 const key=(fitting?'detail:':'')+o.name.split(' · ').at(-1)
 shape(key,o.geometry,fitting)
 for(let i=0;i<o.count;i+=traffic?6:1){
   const m=o.instanceMatrix.array.subarray(i*16,i*16+16),x=m[12],z=m[14]
   let s=tags?.[i]
   if(traffic)s=begin(x,z,'car-'+key)
   if(ride)s=sites.filter(t=>['fair-Sky wheel','fair-Switchback park'].includes(t.key)).sort((a,b)=>Math.hypot(a.x-x,a.z-z)-Math.hypot(b.x-x,b.z-z))[0]
   if(!s){other[key]=(other[key]||0)+1;continue}
   ;(o.userData.tags??=[])[i]=s
   const mat=[key,...[0,1,2,4,5,6,8,9,10,12,13,14].map(j=>round(m[j])),...Array.from(o.instanceColor?.array.subarray(i*3,i*3+3)??[1,1,1],round),o.geometry.attributes.cladding?.getX(i)||0]
   while(s){s.parts.push(mat);s=s.parent}
 }
}
const rng=random(39849)
shapes.crown=[[0,1,0,.42,.6,0,0,.66,.37,-.36,.55,0,0,.67,-.39,0,.25,0],[0,2,1,0,3,2,0,4,3,0,1,4,5,1,2,5,2,3,5,3,4,5,4,1]]
shape('trunk',new T.CylinderGeometry(.019,.036,.55,3,1,true).translate(0,.155,0))
for(let i=0;i<urban.length;i+=4){
 const [x,y,z,h]=urban.slice(i,i+4),a=rng()*Math.PI*2,t=rng(),r=h*(.54+rng()*.39),c=Math.cos(a)*r,s=Math.sin(a)*r
 const m=[c,0,s,0,h,0,-s,0,c,x,y,z].map(round)
 begin(x,z,'urban').parts.push(['crown',...m,round(.02+.064*t),round(.079+.123*t),round(.026+.017*rng()),30],['trunk',...m,.147,.094,.061,0])
}

// Carry parcel IDs through the same bake as district.bin. No authoring files are rewritten.
// Reject stale authoring sources by comparing the whole uncompressed native stream.
const {inflateSync}=await import('node:zlib')
const {pathToFileURL}=await import('node:url')
const {district}=await import(pathToFileURL(resolve(web,'src/urbanPlan.js')))
let bake=read('graphics/tools/district.mjs','utf8')
bake=bake.slice(bake.indexOf('const batches=[]'),bake.indexOf('const stream=')).replace(
 'function add(b,m,c,finish){','function add(b,m,c,finish){report(b,m,c,finish,owner,batches);'
).replace('add(b,m,c,mode);','owner=o.userData.tags[i];add(b,m,c,mode);')
 .replace('const paint=(x,z,w,d,c,b)=>','owner=o.userData.tags[i];const paint=(x,z,w,d,c,b)=>')
 .replace('add(crown,m,','owner=urbanSites[i/4];add(crown,m,')
const urbanSites=sites.filter(s=>s.key==='urban')
function report(b,m,c,finish,owner,batches){
 if(!owner)throw Error('untagged component')
 const key='native-'+batches.indexOf(b)
 if(!shapes[key])shapes[key]=[b.pos,b.idx]
 const rec=[key,...[0,1,2,4,5,6,8,9,10,12,13,14].map(i=>m[i]),...Array.from(c,v=>(Math.min(255,Math.round(Math.sqrt(v)*255))/255)**2),finish]
 while(owner){(owner.baked??=[]).push(rec);owner=owner.parent}
}
const run=new Function('T','district','web','readFileSync','join','city','roofTiles','urban','random','urbanSites','report','ground',
 'let owner;const blocks=[],{architecture,roads,strand,venues}=city.userData;\n'+bake+'\nreturn Buffer.concat(chunks)')
const buf=run(T,district,web,read,resolve,city,roofTiles,urban,random,urbanSites,report,ground)
if(!buf.equals(inflateSync(read('graphics/assets/district.bin'))))throw Error('native district mismatch')
console.log('Matched district.bin',buf.length)

for(let {key,x,z,parts,label,baked=[]} of sites){
 for(const p of parts)if(p[0].startsWith('pave-'))baked.push(p)
 if(!parts.length)continue
 if(x===0&&z===0){x=parts[0][10];z=parts[0][12]}
 ;(groups[key]??=[]).push([round(x),round(z),parts,label,baked])
}
console.log(other,Object.fromEntries(Object.entries(groups).map(([k,v])=>[k,v.length])))
write(draft+'city.json',JSON.stringify({shapes,groups}))

