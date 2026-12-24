import {test} from 'node:test'
import assert from 'node:assert/strict'
import {Vector3} from 'three'
import {loadRocks,measureRocks,baseline,cameras} from './geology.mjs'

const rocks=await loadRocks()
const {coast,alpine,talus,ground}=rocks
const large=coast.tiles.find(t=>!t.small)
const small=coast.tiles.find(t=>t.small)
test('Near, mid and far rocks share six distinct finite 3D shapes and valid indices',()=>{
  const measurements=measureRocks(rocks)
  for(const [name,old] of Object.entries(baseline)){
    assert.ok(measurements[name].triangles>=10*old.triangles,name)
    if(old.forms)assert.ok(measurements[name].forms>=2*old.forms)
  }
  for(const base of [large.base,small.base,talus.base]){
    assert.ok(base.fine.count>base.medium.count&&base.medium.count>base.coarse.count)
    const shapes=Object.values(base.attributes)
    assert.equal(shapes.length,6)
    for(const [i,attribute] of shapes.entries()){
      assert.ok(attribute.array.every(Number.isFinite))
      for(const other of shapes.slice(0,i))assert.notDeepEqual(attribute.array,other.array)
      for(const index of [base.fine,base.medium,base.coarse]){
        assert.ok(index.array.every(v=>v<attribute.count))
        const a=new Vector3(),b=new Vector3(),c=new Vector3()
        for(let k=0;k<index.count;k+=3){
          a.fromBufferAttribute(attribute,index.array[k])
          b.fromBufferAttribute(attribute,index.array[k+1])
          c.fromBufferAttribute(attribute,index.array[k+2])
          assert.ok(b.sub(a).cross(c.sub(a)).lengthSq()>1e-12)
        }
      }
    }
  }
})
test('Relief meshes cover every square metre exactly and retain the ground diagonal',()=>{
  for(const g of alpine.surfaces){
    const p=g.attributes.position,indices=g.index.array
    let area=0
    for(let j=0;j<indices.length;j+=3){
      const [a,b,c]=indices.subarray(j,j+3)
      const x=p.getX(a),z=p.getZ(a),u=p.getX(b),v=p.getZ(b),w=p.getX(c),q=p.getZ(c)
      const twice=(w-x)*(v-z)-(u-x)*(q-z)
      assert.ok(twice>0)
      area+=twice/2
      for(const values of [[x,u,w],[z,v,q],[x+z,u+v,w+q]]){
        assert.equal(Math.floor(Math.min(...values)/32),Math.ceil(Math.max(...values)/32)-1)
      }
    }
    assert.equal(area,128*128)
    const step=Math.max(4,g.userData.spacing)
    for(const edge of [0,128])for(const [u,v] of [['getX','getZ'],['getZ','getX']]){
      const boundary=new Set()
      for(const i of indices)if(p[u](i)===edge)boundary.add(p[v](i))
      assert.equal(boundary.size,128/step+1)
      for(let z=0;z<=128;z+=step)assert.ok(boundary.has(z))
    }
  }
})
test('Coastal instances respect the low-pass corridor, port, apron and seafloor',()=>{
  const styles=[new Set(),new Set()]
  for(const {mesh,small,count} of coast.tiles){
    const {site,stone}=mesh.geometry.attributes
    for(let k=0;k<count;k++){
      const x=site.getX(k),z=site.getZ(k),y=site.getY(k)
      assert.ok(Math.abs(y-ground(x,z))<.004)
      assert.ok(small?y>0:site.getW(k)>1.8)
      assert.ok(!(z>-5280&&z<10100&&Math.abs(x)<605))
      assert.ok(!(x>508&&x<1820&&z>3920&&z<8510))
      assert.ok(!(x>-1940&&x<-830&&z>3400&&z<4240))
      assert.ok(!(x>390&&x<4520&&z>-5860&&z<40))
      styles[+small].add(Math.floor(stone.getW(k)))
    }
  }
  assert.deepEqual(styles.map(types=>types.size),[6,6])
})
test('Nearby instances retain their buffers and are only replaced inside a shared LOD sphere',()=>{
  const batches=[coast.stacks,coast.shingle,talus.close]
  const buffers=batches.map(b=>b.mesh.geometry.attributes.site)
  const active=new Set()
  for(const {eye} of cameras){
    const p=new Vector3(...eye)
    assert.ok(p.y>ground(p.x,p.z))
    for(const low of [false,true,false]){
      alpine.update(p,low);talus.update(p,low)
      for(const [i,b] of batches.entries()){
        const g=b.mesh.geometry,a=g.attributes.site,c=b.center.value
        assert.equal(a,buffers[i])
        assert.equal(b.mesh.visible,g.instanceCount>0)
        if(low)assert.equal(g.instanceCount,0)
        else {
          assert.equal(c.w,b.radius)
          let selected=0
          const cells=i===2?talus.cells:coast.tiles
          for(const cell of cells){
            if(!cell.mesh.visible||cell.small!==b.small)continue
            const src=cell.mesh.geometry,sites=src.attributes.site
            for(let j=0;j<src.instanceCount;j++)if(
              (sites.getX(j)-c.x)**2+(sites.getY(j)-c.y)**2+(sites.getZ(j)-c.z)**2<c.w**2
            )selected++
          }
          assert.equal(g.instanceCount,selected)
        }
        if(g.instanceCount)active.add(i)
        for(let n=0;n<g.instanceCount;n++){
          assert.ok((a.getX(n)-c.x)**2+(a.getY(n)-c.y)**2+(a.getZ(n)-c.z)**2<c.w**2)
        }
      }
    }
  }
  assert.equal(active.size,3)
})
