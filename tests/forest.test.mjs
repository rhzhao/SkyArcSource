import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import * as T from 'three'
import {Forest} from '../src/conifers.js'
import {crown,treeSpecies} from '../src/forestModels.js'
import {meadowModel,meadowSpecies,grassCount} from '../src/meadowModels.js'
import {Meadow} from '../src/meadow.js'
import {groundSource,waterLevel} from '../src/ground.js'

const random=seed=>()=>{seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return (seed>>>0)/4294967296}
const {ground}=groundSource(readFileSync(new URL('../assets/terrain.bin',import.meta.url)))
const light={material:()=>new T.MeshBasicMaterial()}
function validate(g){
  const {position}=g.attributes
  for(const a of Object.values(g.attributes)){
    assert.equal(a.count,position.count)
    assert.ok(a.array.every(Number.isFinite))
  }
  assert.ok(g.index.array.every(i=>i<position.count))
  const a=new T.Vector3(),b=new T.Vector3(),c=new T.Vector3()
  for(let i=0;i<g.index.count;i+=3){
    a.fromBufferAttribute(position,g.index.getX(i))
    b.fromBufferAttribute(position,g.index.getX(i+1)).sub(a)
    c.fromBufferAttribute(position,g.index.getX(i+2)).sub(a)
    assert.ok(b.cross(c).lengthSq()>1e-24,'degenerate face')
  }
  return g.index.count/3
}

test('All eight crowns have three distinct solid levels, bark and individual leaves',()=>{
  const baseline=[1156,948,1152,1152]
  assert.ok(new Set(treeSpecies).size>=8)
  for(const [kind,name] of treeSpecies.entries()){
    const close=crown(kind,true,random),branch=crown(kind,'branch',random)
    const medium=crown(kind,false,random)
    const [high,mid,low]=[close,branch,medium].map(validate)
    assert.ok(high>mid&&mid>low)
    assert.ok(high>=10*baseline[kind%4],name)
    let leaves=0,wood=0
    for(let i=0;i<close.index.count;i+=3){
      const part=close.attributes.surface.getZ(close.index.getX(i))
      if(part===6)leaves++
      if(part===4)wood++
    }
    assert.ok(leaves>3000&&wood>2000,name)
  }
})

test('Close-detail caps retain every eligible tree exactly once across jumps and quality changes',()=>{
  const scene=new T.Scene()
  const forest=new Forest(scene,light,ground,random,[2530,22.64,-3000,16],new T.Texture())
  const eye=new T.Vector3(),counts=treeSpecies.map(()=>0)
  const meshes=scene.children.length
  for(const {data} of forest.tiles){
    const a=data.array
    for(let j=0;j<a.length;j+=8){
      const x=a[j],y=a[j+1],z=a[j+2]
      counts[a[j+4]]++
      assert.ok(y>waterLevel(x,z))
      if(a[j+7]<0)continue
      assert.ok(y>=17)
      assert.ok(x<=790||x>=1540||z<=4180||z>=8200)
      assert.ok(x< -1730||x> -1030||z<3560||z>3970)
      assert.ok(x<=480||x>=1640||z<= -4600||z>= -1360)
      assert.ok((x-8241)**2+(z+9881)**2>=130**2)
      assert.ok((x-8829)**2+(z+7332)**2>=145**2)
      assert.ok(((x-2530)/1600)**2+((z+3000)/2420)**2>=.80999**2)
    }
  }
  assert.ok(counts.every(n=>n>22000))
  assert.ok(counts.reduce((a,b)=>a+b)>=2*189241)
  for(const [x,z] of [[3782.7,2998.3],[4250,4750],[-7420,4070],[1160,7000],[2530,-3000]]){
    eye.set(x,ground(x,z)+3,z)
    for(const low of [false,true]){
      forest.update(eye,low)
      const seen=new Set()
      let fine=0,wanted=0
      for(const {data} of forest.tiles){
        const a=data.array
        for(let j=0;j<a.length;j+=8){
          const r=(low?213:375)*(.63+.017*a[j+3])
          if((a[j]-x)**2+(a[j+1]-eye.y)**2+(a[j+2]-z)**2<r*r)wanted++
        }
      }
      for(const {n,data,level,mesh,shadow} of forest.pools){
        const a=data.array
        assert.ok(n<=data.count)
        assert.equal(mesh.visible,n>0)
        assert.equal(shadow.visible,n>0)
        if(level===true)fine+=n
        for(let j=0;j<8*n;j+=8)seen.add(a[j]+','+a[j+2])
      }
      assert.equal(seen.size,wanted)
      assert.ok(fine<=(low?5:16))
      if(x===3782.7)assert.ok(fine>0)
      assert.equal(scene.children.length,meshes)
    }
  }
})

test('Three grasses and six flowers are terrain-anchored and reuse the same buffers',()=>{
  const meadow=new Meadow(new T.Scene(),light,ground,random)
  assert.ok(grassCount>=3&&meadowSpecies.length-grassCount>=6)
  const storage=meadow.pools.map(p=>p.data)
  const counts=meadowSpecies.map(()=>0)
  for(let i=0;i<meadowSpecies.length;i++)validate(meadowModel(i,random))
  const first=new T.Vector3(3782.7,159.15,2998.3)
  meadow.update(first,false)
  const initial=meadow.pools.map(p=>p.data.array.slice(0,p.total*8))
  for(const [x,z] of [[3782.7,2998.3],[3824.1,3103],[2520,-2950],[1160,6200],
    [-7430,4070],[-1380,3765],[609,-3247],[8241,-9881],[8829,-7332],[3794,1050],[4220,4012]]){
    const eye=new T.Vector3(x,ground(x,z)+2.66,z)
    for(const low of [true,false]){
      meadow.update(eye,low)
      for(const [kind,pool] of meadow.pools.entries()){
        assert.equal(pool.data,storage[kind])
        assert.ok(pool.total<=pool.data.count)
        counts[kind]+=pool.total
        const a=pool.data.array
        for(let i=0;i<pool.total*8;i+=8){
          const u=a[i],y=a[i+1],v=a[i+2]
          assert.ok(Math.abs(y-ground(u,v))<.001)
          assert.ok(y>17&&y>waterLevel(u,v)+9.99)
          assert.ok(Math.abs(u-1160)>480||Math.abs(v-6200)>2060)
          assert.ok(Math.abs(u+1380)>395||Math.abs(v-3765)>253)
          assert.ok(Math.abs(u-1060)>580||Math.abs(v+2980)>1620)
          assert.ok((u-8241)**2+(v+9881)**2>=130**2)
          assert.ok((u-8829)**2+(v+7332)**2>=145**2)
          assert.ok((u+7430)**2+(v-4070)**2>217**2)
          assert.ok(((u-2530)/1600)**2+((v+3000)/2420)**2>.86**2)
        }
      }
    }
  }
  assert.ok(counts.every(n=>n>0))
  meadow.update(new T.Vector3(3700,2200,3000),false)
  assert.ok(meadow.pools.every(p=>!p.mesh.visible))
  meadow.update(first,false)
  for(const [i,p] of meadow.pools.entries())assert.deepEqual(p.data.array.slice(0,p.total*8),initial[i])
})
