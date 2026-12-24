import {buildRadiance} from './irradiance.js'
import {Maritime} from './maritime.js'
import {Harbour} from './harbour.js'
import {buildAirport} from './airport.js'
import {buildCity} from './districts.js'
import {Forest} from './conifers.js'
import {Scree} from './scree.js'
import * as T from 'three'
import {ground,random} from './world.js'
import {gates} from './physics.js'
const normalVertex=`
varying vec3 vP,vN,vC,vSize;
void main(){
 vP=(instanceMatrix*vec4(position,1.)).xyz;
 vN=normalize(mat3(instanceMatrix)*normal);
 vC=instanceColor;
 vSize=vec3(length(instanceMatrix[0].xyz),length(instanceMatrix[1].xyz),length(instanceMatrix[2].xyz));
 gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
}`
const surface=`
varying vec3 vP,vN,vC,vSize;
void main(){
 vec3 n=normalize(vN);
 vec3 p=vP;
 vec3 reflected=reflect(normalize(p-cameraPosition),n);
 float diffuse=max(.0,dot(n,uSun));
 float shadow=airportShade(p+n*.78);
 float ao=.77+.23*smoothstep(24.,32.,p.y);
 vec3 c=vC*(diffuseGI(p,n,vec3(.50,.545,.60)*(.92+.29*n.y))+uWarm*(.66*diffuse)*(1.-shadow*.81))*ao;
 if(vC.r<.19&&vC.b>vC.r*1.28){
   float glare=pow(max(0.,dot(reflected,uSun)),98.);
   c+=reflectedCity(p,n,reflected,atmosphere(reflected))*.21+uRadiance*.72*glare;
 }else{
   c+=uRadiance*pow(max(0.,dot(reflected,uSun)),61.)*.094*(1.-shadow);
 }
 c*=.963+.076*noise(p.xz*.039+p.y*.014);
 c*=1.-planeShadow(p);
 gl_FragColor=vec4(air(c,p),1.);
}`
export class Scenery{
  blocks=[];rings=[]
  constructor(scene,lightSource){
    const mat=lightSource.material(normalVertex,surface)
    const {airport,ramp,airportBlocks}=buildAirport(scene,lightSource,mat,ground,random)
    this.airportBlocks=airportBlocks
    this.airport=airport;this.ramp=ramp
    const {city,roofTiles,urban,updateCity}=buildCity(scene,lightSource,mat,this.blocks,ground,random)
    this.updateCity=updateCity;this.city=city;this.roofTiles=roofTiles
    this.radiance=buildRadiance(lightSource,ground,[city,airport])
    this.maritime=new Maritime(scene,lightSource,ground,random)
    this.harbour=new Harbour(scene,lightSource,ground,random)
    this.scree=new Scree(scene,lightSource,ground,random)
    this.forest=new Forest(scene,lightSource,ground,random,urban)
    for(const [x,y,z] of gates){
      const ring=new T.Mesh(new T.TorusGeometry(128,4,8,96),new T.MeshBasicMaterial({color:0xffb326}))
      ring.position.set(x,y,z);this.rings.push(ring);scene.add(ring)
      const halo=new T.Mesh(new T.TorusGeometry(128,8,8,96),new T.MeshBasicMaterial({color:0xffda68,transparent:true,opacity:.27,depthWrite:false}))
      ring.add(halo)
    }
  }
  update(f,low,eye=f.p){
    const {x,y,z}=f.p
    this.harbour.update(f.p,low)
    this.maritime.update(eye,low)
    // A narrow mast collider; the translucent wake and spinning blade disks
    // do not block the whole channel.
    if(!f.ended&&y<140)for(const [tx,tz,r] of this.maritime.towers){
      if((x-tx)**2+(z-tz)**2<(r+3)**2){f.ended='触及风机';break}
    }
    this.scree.update(f.p,low)
    this.airport.visible=Math.hypot(x-1160,z-6200)<18100
    const dist=Math.hypot(x-2500,z+3000)
    this.city.visible=dist<13500
    if(this.city.visible)this.updateCity(f.p,low)
    for(const mesh of this.ramp)mesh.visible=Math.hypot(x-1320,y-42,z-6140)<(low?2100:4650)
    for(const tile of this.roofTiles){
      const bounds=tile.boundingSphere
      tile.visible=bounds.center.distanceToSquared(f.p)<(bounds.radius+(low?(tile.userData.lowRange??510):(tile.userData.range??1790)))**2
    }
    const nearAirport=Math.abs(x-1300)<570&&Math.abs(z-6200)<1950&&y<220
    if(!f.ended&&nearAirport){
      for(const [bx,bz,w,d,h] of this.airportBlocks)if(y<h+3&&Math.abs(x-bx)<w+4&&Math.abs(z-bz)<d+4){f.ended='触及建筑';break}
    }
    if(!f.ended&&y<780&&(dist<3600||z>=-660&&z<6750&&x>920&&x<3750&&y<270)){
      const footprints=this.blocks
      for(const [bx,bz,w,d,h,bottom=-Infinity,c=1,s=0] of footprints){
        const dx=x-bx,dz=z-bz
        if(y>bottom-3&&y<h+3&&Math.abs(c*dx-s*dz)<w+4&&Math.abs(s*dx+c*dz)<d+4){f.ended='触及建筑';break}
      }
    }
    this.forest.update(f.p,low)
    this.rings.forEach((o,i)=>{
      o.visible=f.route===3&&i>=f.gate&&i<=f.gate+2
      o.material.color.setHex(i===f.gate?0xffb429:0x96eaff)
    })
  }
}
