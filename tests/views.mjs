import {openBrowser} from './chrome.mjs'
import {build} from 'esbuild'
import {mkdirSync,writeFileSync} from 'node:fs'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'

// Freeze world time and pair like-for-like views for the gallery. The old
// tree must contain its own dependency folder, no changes to either build.
const locations=[
  ['coast',[3794,112,1050],[3715,11,1285],1],
  ['windpark',[-646,124,8772],[-1040,94,8430],1],
  ['ferry',[-148,49,8536],[-53,12,8420],0],
  ['buoy',[-181,8,8512],[-158,6,8490],1],
  ['boulevard',[1948,47,-2565],[1954,26,-2622],2],
  ['tarmac',[1186,30,7612],[1154,24,7470],0],
  ['meadow',[3782.7,159.15,2998.3],[3789.5,158.17,3007.9],1],
  ['alps',[4814,1890,-5856],[4848,1866,-5804],1],
  ['burner',[19,3.9,14],[0,.24,1],2],
  ['vapour',[21,11.8,7],[0,0,0],1],
  ['vapor-front',[2,2,-27],[0,0,0],1],
  ['vapor-side',[23,2,-6],[0,0,0],0],
  ['vapor-clear',[23,2,-6],[0,0,0],0]
]
// Optional 0.6 survey uses the same renderer for both source trees.
const flight=(name,steps,eye=[25,3.75,8],look=[0,0,1.6],style=0,sun=0)=>[name,eye,look,sun,steps,style]
const pairs=[
  ['city',[2600,3000,-930],[2500,0,-3000],1],
  ['street',[1948,47,-2565],[1954,26,-2622],2],
  ['apron',[1074,63,6328],[990,31,6238],1],
  ['forest',[3782.7,159.15,2998.3],[3789.5,158.17,3007.9],1],
  ['mountain',[4814,1890,-5856],[4848,1866,-5804],1],
  ['harbour',[-1680,102,3905],[-1480,34,3760],1],
  ['ocean',[-148,49,8536],[-53,12,8420],0],
  ['shore',[3794,112,1050],[3715,11,1285],1],
  flight('cabin',240,[0,1,0],[0,1,-150],0,1),
  flight('airframe',266,[11,5.8,11.5],[0,.2,.3],0,1),
  flight('hold',737),
  ['viaduct',[286,182,-2060],[666,44,-2390],0],
  ['sky',[1420,1940,2260],[4590,2440,-2750],1]
]
const extras=[
  flight('early',537),flight('bloom',589),flight('breakup',636),flight('gone',701),
  ...['amber','aurora','ember'].map((name,i)=>flight(name,242,[13,9,-14],[0,0,-.25],i,1)),
  ['fjord',[9360,1590,-6630],[8920,1264,-7930],0]
]
const reel=process.argv.includes('--bayside')
const districts=process.argv.includes('--districts')||reel
const walk=[
  ['city',[2600,3000,-930],[2500,0,-3000],1],
  ['river',[1525,516,-2000],[2400,22,-2930],1],
  ['town',[1713,330,-141],[2130,31,-763],1],
  ['hill',[4750,1010,4530],[5275,719,4110],0],
  ['sea',[-210,13,8543],[-104,4,8419],0],
  ['lake',[-7400,744,4550],[-7650,734,4400],0],
  ['avenue',[2188,58,-2850],[2210,45,-3130],1],
  ['quay',[1771,64,-2508],[2100,25,-2490],0],
  ['forest',[4381,360,3782],[4370,353,3793],1],
  ['slope',[3090,510,-1700],[3640,115,-2630],1],
  ['shore',[3794,112,1050],[3715,11,1285],1],
  ['suburb',[1900,203,-1270],[2260,62,-1880],1],
  ['ridge',[4250,660,4600],[4890,585,3850],1],
  ['estuary',[18,1215,-1740],[2130,22,-2680],1],
  ['falls',[3460,186,-2714],[3820,102,-2786],1],
  ['lock',[977,146,-2383],[1440,10,-2510],1],
  ['promenade',[2298,53,-2401],[2600,23,-2380],2],
  ['centre',[1090,312,-2220],[2260,107,-3010],0]
]

const survey=process.argv.includes('--survey'),movie=process.argv.includes('--movie')
const old=process.argv.slice(2).find(v=>!v.startsWith('--'))
const cases=old?[[resolve(old),0],[process.cwd(),1]]:[[process.cwd(),1]]
const subset=process.env.SHOTS?.split(',').map(Number)
const browser=await openBrowser()
const errors=[],rows=[]
const dir=reel?'.build/bayside':districts?'.build/districts':movie?'.build/movie':'.build/qa'
mkdirSync(dir,{recursive:true})
try{
  for(const [root,revision] of cases){
    const result=await build({stdin:{contents:`
      import * as T from 'three'
      ${districts&&revision?"import {sceneNear} from './src/precision.js'":''}
      import {World,floor} from './src/world.js'
      import {Lighting} from './src/lighting.js'
      import {Scenery} from './src/scenery.js'
      import {CityShadow,AircraftShadow} from './src/shadow.js'
      import {Plane} from './src/model.js'
      import {Flight} from './src/physics.js'
      import {Atmospherics} from './src/vapour.js'
      import {Optics} from './src/optics.js'
      import {Cockpit} from './src/cockpit.js'
      ${survey&&revision?"import {streetChart} from './src/map.js'":''}
      const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
      renderer.setSize(${movie||reel?1440:1680},${movie||reel?864:1008})
      const gl=renderer.getContext(),pixel=new Uint8Array(4)
      const light=new Lighting(),scene=new T.Scene(),camera=new T.PerspectiveCamera(49,5/3,.38,42000)
      const world=new World(scene,light),scenery=new Scenery(scene,light),shadow=new CityShadow(scenery,light)
      const plane=new Plane(scene,light),airShadow=new AircraftShadow(plane,light),f=new Flight(floor),fx=new Atmospherics(scene,light,plane.root)
      const observer={p:camera.position,route:-1,ended:'view'}
      const optics=new Optics(light)
      light.u.uClouds.value=.86
      light.u.uTrace.value=1
      light.u.uTime.value=0
      ${survey&&revision?"streetChart(scenery.city.userData.roadSegments)":''}
      let cockpit
      window.capture=([name,eye,aim,sun,steps=0,style=0,elapsed=0],moving=false)=>{
        const cabin=name==='cabin' 
        light.set(sun)
        const body=steps>0||name==='burner'||name.startsWith('vap')
        if(!moving||!f.time){
          fx.reset()
          f.reset(steps||name.startsWith('vapor-')?12:5)
        }
        if(plane.setStyle)plane.setStyle(style)
        light.u.uTime.value=elapsed
        light.u.uClouds.value=.86
        if(body){
          const n=steps|| (name==='burner'?245:name.startsWith('vapor-')?589:580)
          const clear=name==='burner'||name==='vapor-clear'
          for(let i=Math.round(f.time*120);i<n;i++){
            f.step()
            fx.update(f,1/120,false,0,clear?0:1,true,cabin)
          }
          light.u.uTime.value=f.time
          camera.position.set(...eye).add(f.p)
          camera.lookAt(new T.Vector3(...aim).add(f.p))
          light.u.uClouds.value=clear?0:.86
        }else{
          camera.position.set(...eye);camera.lookAt(...aim)
        }
        plane.root.visible=body&&!cabin;plane.pose(f,false)
        light.u.uPlane.value.copy(body?f.p:new T.Vector3(0,-500,0))
        camera.fov=cabin?63:body?48:49
        ${districts&&revision?'camera.near=sceneNear(eye[1]-floor(eye[0],eye[2]))':''}
        camera.updateProjectionMatrix();camera.updateMatrixWorld()
        let calls=0,triangles=0
        const render=renderer.render.bind(renderer)
        renderer.render=(target,cam)=>{
          render(target,cam)
          if(target===scene&&cam===camera){
            calls=renderer.info.render.calls
            triangles=renderer.info.render.triangles
          }
        }
        function draw(){
          world.update(camera.position,body?f.p:camera.position)
          scenery.update(observer,false)
          shadow.update(renderer,scene)
          airShadow.update(renderer,scene,body)
          if(optics){
            world.reflect(renderer,scene,camera)
            optics.draw(renderer,scene,camera,false)
          }else renderer.render(scene,camera)
          if(body)fx.refract(renderer,camera)
          if(cabin){
            cockpit??=new Cockpit()
            cockpit.paint(renderer,f,camera.aspect,light,false)
          }
          gl.readPixels(840,504,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
        }
        for(let i=0;i<(moving?1:4);i++)draw()
        renderer.render=render
        return {name,calls,triangles,...(body?{mach:f.mach,lever:f.throttle,cone:fx.amount.x,wake:fx.wake.geometry.instanceCount}:{}),error:gl.getError(),png:renderer.domElement.toDataURL(moving?'image/jpeg':'image/png',.96)}
      }
    `,resolveDir:root},loader:{'.bin':'binary','.mesh':'binary'},write:false,bundle:true,format:'iife'})
    const page=await browser.newPage()
    page.on('pageerror',e=>errors.push(String(e)))
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,1600))})
    await page.addScriptTag({content:result.outputFiles[0].text})
    assert.deepEqual(errors,[])
    if(reel){
      // Six uninterrupted camera moves at 30 fps. Time also drives
      // traffic, trees, offshore buoys, hulls, water and foam.
      const shots=[
        ['river',[1370,530,-1830],[1780,384,-2100],[2380,39,-2870],[2440,39,-2820],1],
        ['avenue',[2186,61,-2762],[2200,60,-2910],[2200,30,-3090],[2230,38,-3190],1],
        ['estuary',[410,830,-1750],[760,645,-2030],[1990,49,-2700],[2040,41,-2840],1],
        ['sea',[-221,6.1,8544],[-209,3.8,8526],[-108,6,8420],[-89,6,8422],0],
        ['lake',[-7400,743,4550],[-7431,741.6,4500],[-7650,734,4400],[-7670,739,4407],1],
        ['forest',[4250,660,4600],[4490,718,4300],[4890,585,3850],[5000,619,3820],1]
      ]
      for(const [name,eye,end,target,look,sun] of shots)for(let i=0;i<120;i++){
        const n=rows.length,t=i/119
        const mix=(a,b)=>a.map((x,j)=>x+(b[j]-x)*t)
        const loc=[name,mix(eye,end),mix(target,look),sun,0,0,n/30]
        const {png,...row}=await page.evaluate(v=>window.capture(v,true),loc)
        assert.equal(row.error,0,errors.join('\n'))
        assert.deepEqual(errors,[])
        writeFileSync(dir+'/177-'+String(n).padStart(3,'0')+'.jpg',Buffer.from(png.split(',')[1],'base64'))
        rows.push({frame:n,...row})
      }
    }else if(movie){
      // One captured game frame per 120 Hz physics step, no interpolated frames.
      for(let i=0;i<300;i++){
        const q=i/299,theta=.11+.30*q
        const loc=flight('sweep',480+i,[26*Math.cos(theta),2.6+4*q,26*Math.sin(theta)])
        const {png,...row}=await page.evaluate(loc=>window.capture(loc,true),loc)
        assert.equal(row.error,0,errors.join('\n'))
        writeFileSync(dir+'/146-'+String(i).padStart(3,'0')+'.jpg',Buffer.from(png.split(',')[1],'base64'))
        rows.push({step:480+i,...row})
      }
    }else for(const [i,loc] of (districts?walk:survey?[...pairs,...extras]:locations).entries()){
      if(i>=(districts?6:survey?pairs.length:10)&&!revision)continue
      const number=districts?(i<6?157+i*2+revision:163+i+(i>13?1:0)):survey?(i<pairs.length?(i>=11?147+2*(i-11):114+2*i)+revision:136+i-pairs.length):(i>=10?100+i:81+2*i+revision)
      if(subset&&!subset.includes(number))continue
      if(survey&&revision&&loc[0]==='street'){
        // Same city intersection, reoriented with the new road.
        loc[1]=[1925.73,47,-2656.72];loc[2]=[1938.63,26,-2711.37]
      }
      const {png,...row}=await page.evaluate(loc=>window.capture(loc),loc)
      const id=number+'-'+row.name+(i>=(districts?6:survey?pairs.length:10)?'':revision?'-after':'-before')
      writeFileSync(dir+'/'+id+'.png',Buffer.from(png.split(',')[1],'base64'))
      assert.deepEqual(errors,[])
      assert.equal(row.error,0,errors.join('\n'))
      assert.ok(row.triangles>100)
      rows.push({id,...row})
    }
    await page.close()
  }
  assert.deepEqual(errors,[])
  console.log(JSON.stringify(rows.sort((a,b)=>parseInt(a.id)-parseInt(b.id)),null,2))
}finally{await browser.close()}
