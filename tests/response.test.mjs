import {test} from 'node:test'
import assert from 'node:assert/strict'
import {PitchResponse} from '../src/response.js'
import {measure,speeds} from './calibration.mjs'

test('One-second stick sweep, 3 heights x 16 airspeeds x 9 deflections',()=>{
  for(const h of [500,1940,7800])for(const v of speeds){
    const {degrees:a}=measure(h,v)
    assert.equal(a[4],0)
    for(let i=1;i<a.length;i++)assert.ok(a[i]>a[i-1],h+' m '+v+' m/s '+a)
  }
})
test('Air density changes low-speed response, full stick peaks before fast cruise',()=>{
  const slow=measure(1940,120).degrees,medium=measure(1940,200).degrees
  const cruise=measure(1940,275).degrees,fast=measure(1940,500).degrees
  assert.ok(slow[8]>measure(7800,120).degrees[8]*1.8)
  assert.ok(medium[8]>slow[8]+6&&medium[8]>cruise[8]&&cruise[8]>fast[8]+10)
  assert.ok(cruise[8]>23&&cruise[8]<24&&cruise[6]>17&&cruise[6]<19)
  assert.ok(cruise[8]>1.30*cruise[6]&&cruise[8]<1.45*cruise[6])
})
test('No discontinuity at speed transitions or added rotation near the surface',()=>{
  const p=new PitchResponse()
  for(const x of [-1,-.75,-.4,-.1,0,.1,.4,.75,1]){
    let cmd,extra
    for(let v=0;v<=580;v+=.5){
      p.update(x,v,1.225,1)
      if(v>0){
        assert.ok(Math.abs(p.command-cmd)<.006)
        assert.ok(Math.abs(p.extra-extra)<.006)
      }
      cmd=p.command;extra=p.extra
      assert.ok(Math.abs(cmd)<=1&&Math.abs(extra)<=.86)
      p.update(x,v,1.225,0)
      assert.equal(p.command,x);assert.equal(p.extra,0)
    }
  }
})

test('Very small pulls do not lower the nose as hands-off trim releases',()=>{
  const fine=Array.from({length:13},(_,i)=>i/100)
  for(const h of [500,1940,7800])for(const v of speeds){
    const a=measure(h,v,fine).degrees
    for(let i=1;i<a.length;i++)assert.ok(a[i]>=a[i-1]-.002,h+' m '+v+' m/s '+a)
  }
})
