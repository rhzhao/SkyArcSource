import * as T from 'three'

const vertex=`
varying vec2 tc;
void main(){
  tc=uv;
  gl_Position=vec4(position.xy,0.,1.);
}`
// Successive footprints retain narrow glints on glass, then spread the
// energy across the wider skirt of the camera's point spread function.
const blur=`
varying vec2 tc;
uniform sampler2D source;
uniform vec2 pixel;
uniform bool extractBright;
vec3 pick(vec2 uv){
  vec3 c=texture2D(source,uv).rgb;
  if(!extractBright)return c;
  float l=dot(c,vec3(.29,.58,.13));
  return c*smoothstep(.69,.99,l)*max(l-.58,0.)*1.9;
}
void main(){
  vec3 s=pick(tc)*.25;
  s+=(pick(tc+pixel)+pick(tc-pixel)+pick(tc+pixel*vec2(1.,-1.))+pick(tc+pixel*vec2(-1.,1.)))*.125;
  s+=(pick(tc+vec2(0.,2.)*pixel)+pick(tc-vec2(0.,2.)*pixel)+pick(tc+vec2(2.,0.)*pixel)+pick(tc-vec2(2.,0.)*pixel))*.0625;
  gl_FragColor=vec4(s,1.);
}`
const finish=`
varying vec2 tc;
uniform sampler2D image,depthMap,hot,halo,veil;
uniform vec2 pixel,clipRange;
uniform vec3 sun;
uniform float projection,warm,clouds,mist;
float distanceAt(float depth){
  return clipRange.x*clipRange.y/(clipRange.y*(1.-depth)+depth*clipRange.x);
}
// Symmetric horizon samples suppress flat pavement and sloped walls.
// Ignore discontinuities well outside the surface neighbourhood.
float horizonPair(vec2 dir,float z,float reach){
  float a=(z-distanceAt(texture2D(depthMap,tc+dir).r))/reach;
  float b=(z-distanceAt(texture2D(depthMap,tc-dir).r))/reach;
  vec2 h=vec2(a,b);
  vec2 visibility=1.-smoothstep(.15,1.9,abs(h));
  vec2 positive=smoothstep(.008,.25,h);
  float curvature=smoothstep(.009,.22,a+b);
  return dot(visibility,positive)*mix(.22,1.,curvature);
}
float contact(float z){
  float r=clamp((.26+z*.011)*projection/z,2.1,27.);
  float reach=r*z/projection*2.3;
  float occ=0.;
  vec2 k=vec2(.82,.57);
  for(int i=0;i<6;i++){
    float ring=.22+float(i)*.148;
    occ+=horizonPair(k*pixel*(r*ring),z,reach*ring);
    k=mat2(.101,.9949,-.9949,.101)*k;
  }
  return 1.-min(.295,occ*.056)*(1.-smoothstep(1100.,4700.,z));
}
float brightness(vec3 c){return dot(c,vec3(.25,.63,.12));}
void main(){
  vec3 c=texture2D(image,tc).rgb;
  float d=texture2D(depthMap,tc).r;
  float z=distanceAt(d);
  if(z<4700.)c*=contact(z);
  vec3 bloom=.40*texture2D(hot,tc).rgb+.34*texture2D(halo,tc).rgb+.26*texture2D(veil,tc).rgb;
  c+=(.21+.11*(1.-warm))*bloom*(1.-c*.77);
  vec2 center=(tc-.5)*vec2(pixel.y/pixel.x,1.);
  if(sun.z>0.){
    vec2 towards=sun.xy-tc;
    float flux=0.;
    // The bright-pass buffers already contain the cloud/terrain silhouettes.
    // Rays stop at the screen edge, and fade with the projected solar disc.
    for(int i=0;i<12;i++){
      vec2 p=tc+towards*((float(i)+.5)*.050);
      flux+=brightness(texture2D(halo,p).rgb);
    }
    vec2 u=towards*vec2(pixel.y/pixel.x,1.);
    float radius=length(u);
    float visibility=sun.z*(1.-.9*mist);
    float shaft=flux*.013*(1.-smoothstep(.08,.62,radius))*(.5+.5*clouds);
    c+=vec3(1.,.826,.615)*shaft*visibility*(1.-c*.73);
    vec2 ghost=center+(sun.xy-.5)*vec2(pixel.y/pixel.x,1.)*.46;
    float aperture=(1.-smoothstep(.043,.048,length(ghost)))+.61*(1.-smoothstep(.1,.118,length(ghost+center*.42)));
    c+=vec3(.27,.7,.62)*aperture*.037*visibility*brightness(texture2D(veil,sun.xy).rgb);
  }
  // Display-referred grade. The source materials already encode daylight.
  c=mix(vec3(brightness(c)),c,1.065);
  c+=vec3(-.009,.002,.019)*(1.-smoothstep(.04,.54,c.g));
  c=c+(c-.46)*(.10*(1.-abs(2.*c-1.)));
  c*=1.-.072*smoothstep(.28,1.13,length(center));
  gl_FragColor=vec4(clamp(c,0.,1.),1.);
  // Optical shock sheets are composited after this pass and still need
  // the world depth, including the fuselage. Instruments draw separately.
  gl_FragDepth=d;
}`

function material(fragmentShader,values,depth=false){
  const uniforms={}
  for(const [k,value] of Object.entries(values))uniforms[k]={value}
  return new T.ShaderMaterial({vertexShader:vertex,fragmentShader,uniforms,depthTest:depth,depthWrite:depth,depthFunc:T.AlwaysDepth})
}
export class Optics{
  constructor(light){
    this.light=light
    this.camera=new T.OrthographicCamera(-1,1,1,-1,0,1)
    this.pass=material(blur,{source:null,pixel:new T.Vector2(),extractBright:true})
    this.screen=material(finish,{image:null,depthMap:null,hot:null,halo:null,veil:null,
      pixel:new T.Vector2(),clipRange:new T.Vector2(),sun:new T.Vector3(),projection:1,warm:1,clouds:1,mist:0},true)
    this.quad=new T.Mesh(new T.PlaneGeometry(2,2),this.pass)
    this.quad.frustumCulled=false
    this.size=new T.Vector2()
    this.buffers=[]
  }
  dispose(){
    for(const b of this.buffers)b.dispose()
    this.buffers.length=0
  }
  draw(renderer,scene,camera,low=false){
    if(low){
      if(this.buffers.length)this.dispose()
      renderer.render(scene,camera)
      return
    }
    const {x:w,y:h}=renderer.getDrawingBufferSize(this.size)
    if(!this.buffers[0]||this.buffers[0].width!==w||this.buffers[0].height!==h){
      this.dispose()
      this.buffers.push(new T.WebGLRenderTarget(w,h,{
        samples:Math.min(4,renderer.capabilities.maxSamples),
        depthTexture:new T.DepthTexture(w,h,T.UnsignedIntType)
      }))
      for(const div of [3,7,14])this.buffers.push(new T.WebGLRenderTarget(Math.ceil(w/div),Math.ceil(h/div),{depthBuffer:false}))
    }
    const [base,b,c,d]=this.buffers
    renderer.setRenderTarget(base)
    renderer.render(scene,camera)
    this.quad.material=this.pass
    for(let i=1;i<4;i++){
      const previous=this.buffers[i-1],u=this.pass.uniforms
      u.source.value=previous.texture
      u.pixel.value.set(1.33/previous.width,1.33/previous.height)
      u.extractBright.value=i===1
      renderer.setRenderTarget(this.buffers[i])
      renderer.render(this.quad,this.camera)
    }
    const u=this.screen.uniforms,l=this.light.u
    u.image.value=base.texture;u.depthMap.value=base.depthTexture
    u.hot.value=b.texture;u.halo.value=c.texture;u.veil.value=d.texture
    u.pixel.value.set(1/w,1/h);u.clipRange.value.set(camera.near,camera.far)
    u.projection.value=h*camera.projectionMatrix.elements[5]*.5
    u.warm.value=l.uWarm.value.b;u.clouds.value=l.uClouds.value;u.mist.value=l.uMist.value
    const p=u.sun.value.copy(l.uSun.value).transformDirection(camera.matrixWorldInverse)
    if(p.z>=-.01)p.z=0
    else{
      p.applyMatrix4(camera.projectionMatrix).multiplyScalar(.5).addScalar(.5)
      p.z=T.MathUtils.smoothstep(Math.min(p.x,p.y,1-p.x,1-p.y),-.16,.05)
    }
    this.quad.material=this.screen
    renderer.setRenderTarget(null)
    renderer.render(this.quad,this.camera)
  }
}
