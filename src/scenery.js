import * as T from 'three'
import {ground,random} from './world.js'
import {gates} from './physics.js'
const normalVertex=`
varying vec3 vP,vN,vC;
attribute vec3 color;
void main(){
 vP=position;vN=normal;vC=color;gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);
}
`
const surface=`
varying vec3 vP,vN,vC;
void main(){
 vec3 n=normalize(vN);
 vec3 p=vP;
 float diffuse=max(0.,dot(n,uSun));
 vec3 c=vC;
 if(p.y>29.&&abs(n.y)<.1&&p.z<0.){
   vec2 facade=vec2(dot(p.xz,n.zx),p.y)*vec2(.31,.27);
   float gloss=smoothstep(.03,.18,fract(facade.x))*smoothstep(.06,.21,fract(facade.y));
   gloss=mix(gloss,.64,smoothstep(900.,3600.,distance(p,cameraPosition)));
   vec3 dir=reflect(normalize(p-cameraPosition),n);
   vec3 pane=.18*c+.57*mix(vec3(.13,.24,.35),atmosphere(dir),smoothstep(-.48,.35,dir.y));
   pane*=.81+.19*smoothstep(.04,.36,fract(facade.y*.25));
   pane+=.19*pow(max(0.,dot(dir,uSun)),40.);
   float on=step(.67,noise(floor(facade)*.027))*step(uWarm.g,.75);
   c=mix(c,pane+vec3(.85,.57,.27)*on,gloss*.85);
 }
 c*=.57+.18*n.y+uWarm*(.62*diffuse);
 if(p.y<26.&&p.z>0.)c*=.88+.18*noise(p.xz*.022)+.063*noise(p.xz*.31);
 if(p.z<0.){
   float s=cityShade(p+n*1.8);
   c*=1.-.46*s;
   c*=.78+.22*smoothstep(22.,69.,p.y);
   if(p.y<22.35&&n.y>.9){
     vec2 q=abs(mod(p.xz-vec2(1450.,-4640.),vec2(144.,140.))-vec2(72.,70.));
     if((q.y<.46&&fract(p.x*.075)<.55)||(q.x<.46&&fract(p.z*.075)<.55))c+=vec3(.28,.25,.157);
   }
 }else if(p.y<24.1&&abs(p.x-1160.)<55.){
   vec4 grit=texture2D(uNoise,p.xz*.086);
   c*=.953+.097*grit.g+.079*(grit.a-.5);
   float skid=abs(abs(p.x-1160.)-4.);
   c*=1.-.27*(1.-smoothstep(.5,2.8,skid))*noise(vec2(p.x*.31,p.z*.002));
   if(abs(fract(p.z*.043)-.5)<.0027)c*=.71;
 }
 c*=1.-planeShadow(p);
 gl_FragColor=vec4(air(c,p),1.);
}`
class Batch{
  pos=[];col=[];norm=[]
  cube=new T.BoxGeometry().toNonIndexed()
  box(x,y,z,w,h,d,c){
    let p=this.cube.attributes.position.array,n=this.cube.attributes.normal.array
    for(let i=0;i<p.length;i+=3){
      this.pos.push(x+w*p[i],y+h*p[i+1],z+d*p[i+2])
      this.norm.push(n[i],n[i+1],n[i+2])
      this.col.push(...c)
    }
  }
  draw(scene,material){
    const g=new T.BufferGeometry()
    for(const [key,list] of [['position',this.pos],['normal',this.norm],['color',this.col]])g.setAttribute(key,new T.Float32BufferAttribute(list,3))
    const obj=new T.Mesh(g,material)
    scene.add(obj)
    this.cube.dispose()
    return obj
  }
}
const dark=[.16,.193,.219],light=[.85,.87,.88],concrete=[.44,.46,.48],gold=[1,.67,.16],blue=[.19,.34,.42]
export class Scenery{
  trees=[];blocks=[];rings=[]
  constructor(scene,lightSource){
    const mat=lightSource.material(normalVertex,surface)
    const runway=new Batch(),b=runway.box.bind(runway)
    b(1160,24.015,6200,118,.035,3260,dark)
    for(const s of [-1,1]){
      b(1160+53*s,24.055,6200,1,.04,3240,light)
      for(let i=0;i<110;i++){
        b(1160+s*57,24.34,4600+i*29.4,.58,.61,.65,gold)
      }
      for(let i=0;i<6;i++)for(let z of [4680,7720])b(1160+s*(5+7.5*i),24.06,z,4.4,.05,86,light)
      for(let i=0;i<5;i++)for(let z of [4850+i*90,7550-i*90])b(1160+s*27,24.06,z,6,.05,43,light)
    }
    for(let i=0;i<55;i++)b(1160,24.07,4750+i*54,2,.056,25,light)
    b(1321,24.03,6140,194,.05,1860,concrete)
    for(let z of [5300,6140,7000])b(1240,24.02,z,52,.036,67,concrete)
    for(let z=5470;z<=6900;z+=208){
      b(1360,40,z,90,32,119,light);b(1360,56,z,94,3,126,blue)
      b(1315,37,z,2,27,103,concrete)
      for(let i=0;i<6;i++)b(1313,43,z-40+i*16,2,4,14,blue)
    }
    b(1287,55,6260,20,62,20,light);b(1287,88,6260,33,7,35,blue)
    b(1287,93,6260,36,3,37,light);b(1287,105,6260,1,26,1,dark)
    this.airport=runway.draw(scene,mat)
    const r=random(9231)
    const city=new Batch(),add=city.box.bind(city)
    const urban=[],street=random(336)
    const palette=[blue,[.48,.58,.64],[.61,.56,.491],[.54,.52,.45],[.31,.36,.41],[.68,.731,.776]]
    for(let x=1450;x<3720;x+=144){
      for(let z=-4640;z<-1220;z+=140){
        if(Math.hypot((x-2530)/1600,(z+3000)/2420)>.738)continue
        const h=ground(x,z)
        add(x,h+.10,z,144,.15,140,dark)
        const park=street()>.91
        add(x,h+.32,z,130,.35,126,park?[.17,.33,.173]:[.41,.45,.44])
        for(let l=-49;l<56;l+=17)for(const sx of [-57,57]){
          if(street()<.7)urban.push(x+sx,h+.4,z+l,9+street()*10)
        }
        if(park){
          for(let l=0;l<65;l++)urban.push(x+street()*112-56,h+.4,z+street()*110-55,12+street()*12)
          continue
        }
        for(let l=0;l<9;l++){
          const a=street()*123-61
          if(street()>.62)add(x+a,h+.77,z+(street()>.5?67:-67),4.1,1.3,1.84,street()>.53?light:blue)
        }
        if(r()<.115)continue
        const alt=27+285*Math.exp(-((x-2200)**2+(z+2860)**2)/492000)*r()
        for(let j=0;j<3;j++){
          const w=27+r()*26,d=24+r()*26,y=(.39+r()*.66)*alt
          const px=x+(j===0?-29:31),pz=z+(j===0?0:j===1?-31:33)
          add(px,h+y*.5,pz,w,y,d,palette[Math.floor(r()*palette.length)])
          this.blocks.push([px,pz,w*.5,d*.5,h+y])
          add(px,h+y+.8,pz,w+1,1.6,d+1,street()>.41?concrete:light)
          if(street()>.35)add(px+w*.16,h+y+2.9,pz-d*.18,7.7,3.8,8.9,blue)
          if(y>120&&street()>.38){
            add(px,h+y+10,pz,w*.78,23,d*.78,blue)
            add(px,h+y+23,pz,w*.84,2,d*.84,concrete)
            this.blocks.at(-1)[4]+=24
          }
          if(y>80){
            for(let level=30;level<y-2;level+=39)add(px,h+level,pz,w+.91,1.3,d+.91,concrete)
          }
          if(y>60){
            add(px,h+y+4,pz,w*.55,8,d*.45,concrete)
            if(y>149)add(px,h+y+15,pz,.9,30,.9,light)
          }
        }
      }
    }
    this.city=city.draw(scene,mat)
    const treeMat=lightSource.material(`
      attribute vec4 tree;
      varying vec3 vP,vC;
      void main(){
         float h=tree.w;
         vP=tree.xyz+position*h;
         vC=mix(vec3(.021,.085,.069),vec3(.186,.326,.18),.38+normal.y*.16+normal.x*.12+.35*fract(h*.71));
         vC*=.51+position.y*.79;
         gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
      }`,`varying vec3 vP,vC;
      void main(){gl_FragColor=vec4(air(vC*(.8+.15*uWarm.z),vP),1.);}`,{},{side:T.FrontSide})
    const pine=new T.ConeGeometry(.23,1.2,6,3,true).translate(0,.40,0)
    const needles=pine.getAttribute('position')
    for(let i=0;i<needles.count;i++){
      const factor=1.02+.26*Math.sin(i*70.33)
      needles.setXYZ(i,needles.getX(i)*factor,needles.getY(i)+.064*Math.cos(i*8),needles.getZ(i)*factor)
    }
    pine.computeVertexNormals()
    for(let ix=-4;ix<=3;ix++)for(let iz=-6;iz<=5;iz++){
      const list=ix===1&&iz===-2?urban:[],cx=ix*1600+800,cz=iz*1600+800
      for(let i=0;i<78;i++){
        const u=cx+r()*1510-755,v=cz+r()*1510-755
        for(let j=0;j<54;j++){
          const x=u+(r()+r()-1)*159,z=v+(r()+r()-1)*159,y=ground(x,z)
          if(y<11||y>741+r()*117||(x>790&&x<1540&&z>4180&&z<8200)||
             Math.hypot((x-2530)/1600,(z+3000)/2420)<.81||Math.abs(ground(x+6,z)-y)>4)continue
          list.push(x,y,z,9+r()*16)
        }
      }
      if(!list.length)continue
      const g=new T.InstancedBufferGeometry()
      g.index=pine.index;g.attributes={...pine.attributes}
      g.setAttribute('tree',new T.InstancedBufferAttribute(new Float32Array(list),4))
      g.instanceCount=list.length/4;g.boundingSphere=new T.Sphere(new T.Vector3(cx,400,cz),list===urban?2800:1410)
      const m=new T.Mesh(g,treeMat)
      this.trees.push(m);scene.add(m)
    }
    for(const [x,y,z] of gates){
      const ring=new T.Mesh(new T.TorusGeometry(128,4,8,96),new T.MeshBasicMaterial({color:0xffb326}))
      ring.position.set(x,y,z);this.rings.push(ring);scene.add(ring)
      const halo=new T.Mesh(new T.TorusGeometry(128,8,8,96),new T.MeshBasicMaterial({color:0xffda68,transparent:true,opacity:.27,depthWrite:false}))
      ring.add(halo)
    }
  }
  update(f,low){
    const {x,y,z}=f.p
    this.airport.visible=Math.hypot(x-1160,z-6200)<10000
    const dist=Math.hypot(x-2500,z+3000)
    this.city.visible=dist<13500
    if(dist<2340&&y<400&&!f.ended){
      for(const [bx,bz,w,d,h] of this.blocks){
        if(y<h+3&&Math.abs(x-bx)<w+4&&Math.abs(z-bz)<d+4){f.ended='触及建筑';break}
      }
    }
    for(const mesh of this.trees){
      const d=mesh.geometry.boundingSphere.center.distanceTo(f.p)
      mesh.visible=d<(low?3200:5200)
      mesh.geometry.instanceCount=Math.floor(mesh.geometry.attributes.tree.count*Math.min(1,Math.max(0,((low?3200:5200)-d)/2000)))
    }
    this.rings.forEach((o,i)=>{
      o.visible=f.route===3&&i>=f.gate&&i<=f.gate+2
      o.material.color.setHex(i===f.gate?0xffb429:0x96eaff)
    })
  }
}
