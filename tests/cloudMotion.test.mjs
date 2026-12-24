import test from 'node:test'
import assert from 'node:assert/strict'
import * as T from 'three'
import {CloudTrail,occupiedBox} from '../src/cloudMotion.js'
import {CloudPass} from '../src/cloudPass.js'

test('banked turn preserves historical wing axes and advects wet samples only while fresh',()=>{
 const sample=(x,z,d,t,bank)=>({p:new T.Vector3(x,10,z),d,t,cloud:.8,q:new T.Quaternion().setFromAxisAngle(new T.Vector3(0,0,1),bank)})
 const wake={mesh:{visible:true},count:3,head:0,ring:[sample(0,0,0,0,0),sample(0,20,20,1,0),sample(20,20,40,1.5,Math.PI/2)],prev:sample(40,20,60,2,0)}
 const trail=new CloudTrail()
 trail.read(wake)
 assert.equal(trail.count.value,2)
 assert.ok(Math.abs(trail.spans[1].y-1)<1e-6)
 assert.equal(trail.spans[2].x,1)
 assert.deepEqual(trail.knots[2].toArray(),[2.8,8.5,20,.8])
 wake.mesh.visible=false
 trail.read(wake)
 assert.equal(trail.count.value,0)
 wake.mesh.visible=true
 for(const s of [...wake.ring,wake.prev]) s.cloud=0
 trail.read(wake)
 assert.equal(trail.count.value,0)
})
test('packed density field bounds respect slice stride and interpolation margin',()=>{
 const data=new Uint8Array(4*16*32*16)
 data[4*(256+8+16*2+512*15)]=1
 data[0]=255
 assert.deepEqual(occupiedBox(data,256,16,16,16,512),{lo:[.25,0,11/16],hi:[13/16,7/16,1]})
})
test('camera cuts, resize, weather changes and restarts invalidate cloud history',()=>{
 const volume={obj:new T.Mesh(new T.InstancedBufferGeometry(),new T.ShaderMaterial({uniforms:{uCloudJitter:{value:0}}}))}
 const pass=new CloudPass(new T.Scene(),volume),camera=new T.PerspectiveCamera()
 const renderer={domElement:{width:801,height:601},getRenderTarget(){},getClearAlpha(){},getClearColor(){},setRenderTarget(){},setClearColor(){},render(){camera.updateMatrixWorld()}}
 let time=0
 function frame(weather=1){
   volume.obj.visible=true
   pass.draw(renderer,camera,volume,time+=.02,weather,0)
   return pass.u.history.value
 }
 assert.equal(frame(),0)
 assert.ok(frame()>0)
 camera.rotateY(1)
 assert.equal(frame(),0)
 assert.ok(frame()>0)
 renderer.domElement.width=720
 assert.equal(frame(),0)
 assert.ok(frame()>0)
 assert.equal(frame(2),0)
 assert.ok(frame(2)>0)
 pass.reset()
 assert.equal(frame(2),0)
})
