import * as T from 'three'
import {QuayKit} from './quayKit.js'
import {village,lighthouse} from './quayVillage.js'
import {harbourFleet} from './quayFleet.js'

export class Harbour{
  constructor(scene,light,ground,random){
    const kit=new QuayKit(ground)
    const group=this.group=new T.Group(),detail=this.detail=new T.Group()
    group.name='Fishing harbour';detail.name='Joinery and contact shadows'
    scene.add(group);group.add(detail)
    village(kit,ground,random(493447))
    harbourFleet(kit,ground,random(293895))
    this.beams=lighthouse(kit,ground,group,light)
    this.time=light.u.uTime
    this.boxes=kit.build(group,detail,light)
  }
  update(eye,low){
    const dist=Math.hypot(eye.x+1380,eye.y-40,eye.z-3755)
    this.group.visible=dist<(low?3450:5900)
    this.detail.visible=dist<(low?920:1750)
    this.boxes.count=dist<(low?1210:2050)?this.boxes.instanceMatrix.count:this.boxes.userData.structural
    this.beams.rotation.y=this.time.value*.972
  }
}
