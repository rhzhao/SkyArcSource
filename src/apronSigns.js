import * as T from 'three'
import {white,frame,ink,alum,gold,red,navy,steel} from './apronKit.js'

// Five by seven stroke coordinates. Each character consists of paths on
// a 5 by 7 lattice so the atlas works without installed fonts or a DOM.
const paths={
  0:'103041453616050110',1:'022026 0646',2:'0110304142050646',
  3:'003041423313 3344453606',4:'3036 300444',5:'400003334445361605',
  6:'40100105163645443303',7:'00403116',8:'103041423313020110 1304051636454433',
  9:'06364541301001021343',
  A:'060110304146 0343',B:'06003041423303 3344453606',C:'4130100105163645',
  D:'06003041453606',E:'40000646 0333',F:'400006 0333',G:'41301001051636454323',
  H:'0006 4046 0343',I:'0040 2026 0646',K:'0006 4004 1346',L:'000646',
  M:'0600234046',N:'06004640',O:'103041453616050110',P:'06003041423303',
  R:'06003041423303 2346',S:'413010010213334445361605',T:'0040 2026',
  U:'000516364540',V:'002640',W:'0005234540',X:'0046 0640',Y:'002340 2326',
  '-':'0343','>':'114315','<':'310335','/':'4006'
}
const vertex=`
attribute vec3 background,foreground;
varying vec3 vP,vBack,vFront;
varying vec2 vUv;
void main(){
 vP=position;vUv=uv;vBack=background;vFront=foreground;
 gl_Position=projectionMatrix*viewMatrix*vec4(position,1.);
}
`
const fragment=`
uniform sampler2D uLettering;
varying vec3 vP,vBack,vFront;
varying vec2 vUv;
void main(){
 float glyph=texture2D(uLettering,vUv).r;
 vec3 face=mix(vBack,vFront,glyph);
 face*=.85+.13*uWarm+.072*noise(vP.xz*.17+vP.y*.42);
 gl_FragColor=vec4(air(face,vP),1.);
}
`

export function signs(group,light,kit){
  const atlasWidth=1024,tile=256,rows=16,height=rows*64
  const bytes=new Uint8Array(atlasWidth*height),labels=new Map()
  const points=[],coords=[],fg=[],bg=[]
  function label(text){
    if(labels.has(text))return labels.get(text)
    const index=labels.size,ox=index%4*tile,oy=Math.floor(index/4)*64
    const scale=Math.min(7.1,244/(text.length*6-1)),width=(text.length*6-1)*scale+1.5*scale
    const x0=ox+(tile-width)/2+1.25*scale,y0=oy+32-3*scale
    for(let j=0;j<text.length;j++){
      if(text[j]===' ')continue
      for(const line of paths[text[j]].split(' ')){
        for(let k=0;k+3<line.length;k+=2){
          const ax=x0+(6*j+Number(line[k]))*scale,ay=y0+Number(line[k+1])*scale
          const dx=scale*(line[k+2]-line[k]),dy=scale*(line[k+3]-line[k+1])
          const n=Math.ceil(Math.hypot(dx,dy)*1.1),radius=.595*scale
          for(let i=0;i<=n;i++){
            const cx=ax+dx*i/n,cy=ay+dy*i/n
            for(let v=Math.floor(cy-radius);v<=cy+radius+1;v++)for(let u=Math.floor(cx-radius);u<=cx+radius+1;u++){
              const opacity=Math.max(0,Math.min(1,radius+.49-Math.hypot(u-cx,v-cy)))
              const idx=v*atlasWidth+u
              bytes[idx]=Math.max(bytes[idx],Math.round(255*opacity))
            }
          }
        }
      }
    }
    const span=[ox+(tile-width)/2,oy,width]
    labels.set(text,span)
    return span
  }
  function face(text,x,y,z,w,h,yaw,base,letter){
    const [u,v,span]=label(text),r=Math.cos(yaw),s=Math.sin(yaw)
    for(const [i,j] of [[0,0],[1,0],[1,1],[0,0],[1,1],[0,1]]){
      points.push(x+(i-.5)*w*r,y+(j-.5)*h,z-(i-.5)*w*s)
      coords.push((u+i*span)/atlasWidth,(v+2+60*(1-j))/height)
      fg.push(...letter);bg.push(...base)
    }
  }
  const b=kit.box
  function board(front,back,x,z,width,h,base,letter){
    const y=24.44+h/2
    for(const s of [-1,1]){
      b(x+width*.32*s,24.39,z,.21,.71,.23,steel)
      b(x+width*.32*s,24.12,z,.78,.19,.66,frame)
    }
    b(x,y,z,width+.21,h+.19,.37,frame)
    face(front,x,y,z+.225,width,h,0,base,letter)
    face(back,x,y,z-.225,width,h,Math.PI,base,letter)
  }
  // The two sides count down in opposite directions.
  for(let j=1;j<=9;j++){
    const z=6200+304.8*(j-5)
    board(String(j),String(10-j),1091,z,2.46,2.72,ink,white)
  }
  for(let j=0;j<3;j++){
    const z=[5300,6140,7000][j],name='A'+(j+1)
    for(const s of [-1,1]){
      board(name+' >','< '+name,1222,z+s*41,5.41,1.59,gold,ink)
      board(name,name,1265,z+s*29,3.19,1.63,ink,gold)
      const pz=z+s*25.6
      b(1224.8,25.18,pz,.41,1.76,7.2,frame)
      face('18-36',1225.08,25.18,pz,6.99,1.58,Math.PI/2,red,white)
      for(const dir of [-1,1])b(1224.8,24.31,pz+dir*2.5,.22,.57,.21,steel)
    }
  }
  function facade(text,x,y,z,w,h,c,letters=white){
    b(x,y,z,.61,h+.41,w+.51,frame)
    face(text,x-.39,y,z,w,h,-Math.PI/2,c,letters)
  }
  for(const [x,y,z,text,trim,roof] of [[1322,37,5935,'SKYARC  01',gold,41.6],[1311,42,6470,'SKYARC  02',[.05,.73,.68],54]]){
    facade(text,x,y,z,32,5.9,navy)
    b(x-.43,y-3.29,z,.32,.41,32.51,trim)
    for(const side of [-1,1])kit.beam([x,y+2.9,z+side*13.2],[x+4.74,roof,z+side*13.2],.36,.36,alum)
  }
  facade('CARGO',1323,38,5657,18.6,3.87,navy,gold)
  for(const dz of [-6,6])kit.beam([1323,36,5657+dz],[1334,32,5657+dz],.44,.44,steel)
  facade('H1',1300.08,46.92,5470,5.81,2.64,navy)
  facade('FIRE',1307.91,37.95,6912,11.25,3.2,red)
  for(const side of [-1,1])kit.beam([1308,37.95,6912+side*3.72],[1314,37.95,6912+side*3.72],.41,.4,steel)
  const texture=new T.DataTexture(bytes,atlasWidth,height,T.RedFormat)
  texture.generateMipmaps=true;texture.magFilter=T.LinearFilter
  texture.minFilter=T.LinearMipmapLinearFilter;texture.needsUpdate=true
  const geometry=new T.BufferGeometry()
  geometry.setAttribute('position',new T.Float32BufferAttribute(points,3))
  geometry.setAttribute('uv',new T.Float32BufferAttribute(coords,2))
  geometry.setAttribute('background',new T.Float32BufferAttribute(bg,3))
  geometry.setAttribute('foreground',new T.Float32BufferAttribute(fg,3))
  const material=light.material(vertex,fragment,{uLettering:{value:texture}},{
    side:T.FrontSide,polygonOffset:true,polygonOffsetUnits:-1,polygonOffsetFactor:-.25
  })
  const mesh=new T.Mesh(geometry,material)
  mesh.name='Runway and terminal signs';group.add(mesh)
  return mesh
}
