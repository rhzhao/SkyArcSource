import * as T from 'three'

// Four silhouettes are drawn only once. Each bough carries progressively
// smaller sprays. The grey channels store lightness, wood and needle tips.
function atlas(rng){
  const canvas=document.createElement('canvas')
  canvas.width=1024;canvas.height=512
  const c=canvas.getContext('2d')
  function stroke(x,y,u,v,w,g,wood=0){
    c.strokeStyle='rgb('+g+','+wood+','+Math.round(g*.86)+')'
    c.lineWidth=w;c.beginPath();c.moveTo(x,y);c.lineTo(u,v);c.stroke()
  }
  function spray(x,y,dx,dy,width,l,order){
    const u=x+dx,v=y+dy
    stroke(x,y,u,v,width,l)
    if(!order)return
    const n=order===2?12:5
    for(let i=0;i<n;i++){
      const t=(i+rng())/n,a=(1-.75*t)*(.24+.33*rng())
      const ax=(.42+.61*rng())*dx*a,ay=(i%2?-1:1)*Math.abs(dx)*a*.79+dy*.15
      spray(x+dx*t,y+dy*t,ax,ay,width*.58,Math.min(255,Math.round(l*(.87+.5*rng()))),order-1)
    }
  }
  for(let j=0;j<4;j++){
    const x=128+256*j
    stroke(x,490,x,34,6,91,255)
    for(let i=0;i<126;i++){
      const t=1-i/130,y=12+t*(360+17*j)
      const angle=i*2.397+.16*rng()
      const r=(.26+.74*rng())*(j===1?72:95)*Math.pow(t,.62+j*.14)+3
      spray(x,y,Math.cos(angle)*r,r*(.08+.26*rng())-6,5.1,Math.round(65+65*rng()+42*(1-t)),2)
    }
    stroke(x,50,x,8,3,196)
  }
  const t=new T.CanvasTexture(canvas)
  t.anisotropy=2
  return t
}
export function conifers(light,rng){
  // Two interlocking crowns plus one terrain-aligned patch of contact shade.
  const g=new T.BufferGeometry()
  const points=[],uv=[],idx=[]
  for(let i=0;i<3;i++){
    const n=i*4
    for(const [x,y] of [[-1,0],[1,0],[1,1],[-1,1]]){
      if(i===2)points.push(x*.31,-1,(y-.5)*.62)
      else points.push(i?0:x*.273,y,i?x*.273:0)
      uv.push(x*.5+.5,y)
    }
    idx.push(n,n+1,n+2,n,n+2,n+3)
  }
  g.setAttribute('position',new T.Float32BufferAttribute(points,3))
  g.setAttribute('uv',new T.Float32BufferAttribute(uv,2))
  g.setIndex(idx)
  const mat=light.material(`
    attribute vec4 tree;
    uniform sampler2D uTerrain;
    uniform float uTime;
    uniform vec3 uSun;
    varying vec3 vP;
    varying vec2 vUV;
    varying vec4 vTint;
    void main(){
      float h=tree.w,seed=fract(h*13.127);
      float angle=h*2.1;
      mat2 rotate=mat2(cos(angle),sin(angle),-sin(angle),cos(angle));
      vec3 p=tree.xyz;
      float t=position.y;
      vec2 xz=rotate*position.xz;
      vP=p;vP.xz+=xz*h;
      if(t<0.){
        vP.xz-=uSun.xz*h*.15;
        if(distance(cameraPosition,p)<1200.){
          float alt=dot(textureLod(uTerrain,(vP.xz/32.+512.5)/1025.,0.).rg,vec2(4080.,15.9375))-256.;
          vP.y=alt+.43;
        }else vP=p;
      }else{
        vP.y+=h*(t*1.11-.115);
        vP.x+=t*t*sin(p.z*.062+uTime*1.6)*.23;
      }
      vUV=uv;
      float direct=.42+.42*dot(normalize(vec3(xz.x,.19,xz.y)),uSun);
      vTint=vec4(seed,fract(h*.38),direct,t);
      gl_Position=projectionMatrix*viewMatrix*vec4(vP,1.);
    }`,`
    uniform sampler2D uFir;
    varying vec3 vP;
    varying vec2 vUV;
    varying vec4 vTint;
    void main(){
      if(vTint.w<0.){
        float a=1.-smoothstep(.04,.49,length(vUV-.5));
        if(a<.33)discard;
        gl_FragColor=vec4(.031,.066,.04,.55*a);
        return;
      }
      vec4 needle=texture2D(uFir,vec2((floor(vTint.x*4.)+vUV.x)*.25,vUV.y));
      if(needle.a<.22)discard;
      vec3 tint=mix(vec3(.057,.152,.128),vec3(.198,.299,.124),vTint.y);
      vec3 col=mix(tint*(.41+1.10*needle.r),vec3(.167,.11,.078),needle.g);
      col*=.57+vUV.y*.66;
      col*=.69+(.27+.49*vTint.z)*uWarm;
      col+=.079*pow5(vUV.y)*uRadiance;
      col*=1.-.34*shade(vP);
      gl_FragColor=vec4(air(col,vP),smoothstep(.20,.7,needle.a));
    }`,{uFir:{value:atlas(rng)}},{alphaToCoverage:true})
  return {pine:g,treeMat:mat}
}
