import {Quaternion,Vector3} from 'three'
// Transport the camera up vector through vertical flight. A short roll lag
// lets the player see the bank before the horizon follows. No yaw wrap.
export class Chase{
  q=new Quaternion()
  dir=new Vector3()
  next=new Vector3()
  delta=new Quaternion()
  reset(q){
    this.q.copy(q)
    this.dir.set(0,0,-1).applyQuaternion(q)
  }
  follow(q,dt){
    const k=1-Math.exp(-dt*14)
    this.next.set(0,0,-1).applyQuaternion(q)
    this.next.lerp(this.dir,1-k).normalize()
    this.delta.setFromUnitVectors(this.dir,this.next)
    this.q.premultiply(this.delta).slerp(q,1-Math.exp(-dt*4.9)).normalize()
    this.dir.set(0,0,-1).applyQuaternion(this.q)
    return this.q
  }
}
