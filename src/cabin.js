import * as T from 'three'

// Material index travels with each vertex, so the rubber seals, anodized
// panels, satin aluminium and illuminated insets can share a geometry batch.
export const finishes=[
  [0x202e3d,.14],[0x3b4a5d,.27],[0x78899a,.56],[0x0b131c,0],
  [0xff9d32,.32],[0xb7c2ca,.82],[0x111a23,.06],[0xc3ac85,.63],
  [0xebeeeb,.09],[0x77e7d2,2],[0xffbe4d,2],[0x253540,.12]
].map(([color,finish])=>({color:new T.Color(color),finish}))

// Finishes 3 through 6 encode four smoked lens channels. The meter inherits
// the existing body shader so all lenses stay in the static geometry batches.
export const boostLenses=[0xff962e,0xffb136,0xffc751,0xffdd8a].map((color,i)=>
  finishes.push({color:new T.Color(color),finish:3+i})-1)

export function surface(sun){
  // Seeded powder-coat grain. Let the sampler average fine detail away on phones.
  const grain=new Uint8Array(128*128)
  let state=173
  for(let i=0;i<grain.length;i++){
    state=(Math.imul(state,1664525)+1013904223)>>>0
    grain[i]=state>>>24
  }
  const map=new T.DataTexture(grain,128,128,T.RedFormat)
  map.wrapS=map.wrapT=T.RepeatWrapping
  map.generateMipmaps=true;map.minFilter=T.LinearMipmapLinearFilter
  map.magFilter=T.LinearFilter;map.needsUpdate=true
  return new T.ShaderMaterial({
    uniforms:{sun:{value:sun.position},warm:{value:sun.color},grain:{value:map},boost:{value:0}},
    vertexShader:`
      attribute vec4 finish;
      varying vec4 vFinish;
      varying vec3 vN,vP;
      varying vec2 vUv;
      void main(){
        vec4 p=vec4(position,1.);
        vec3 n=normal;
        #ifdef USE_INSTANCING
          mat3 m=mat3(instanceMatrix);
          n=m*(n/vec3(dot(m[0],m[0]),dot(m[1],m[1]),dot(m[2],m[2])));
          p=instanceMatrix*p;
        #endif
        vN=normalMatrix*n;
        vP=(modelViewMatrix*p).xyz;
        vFinish=finish;
        vUv=uv;
        gl_Position=projectionMatrix*vec4(vP,1.);
      }`,
    fragmentShader:`
      uniform vec3 sun,warm;
      uniform sampler2D grain;
      uniform float boost;
      varying vec4 vFinish;
      varying vec3 vN,vP;
      varying vec2 vUv;
      void main(){
        vec3 V=normalize(-vP),N=normalize(vN),R=reflect(-V,N);
        float metal=min(1.,vFinish.a);
        float grainValue=texture2D(grain,vUv).r-.5;
        float nv=clamp(dot(N,V),0.,1.);
        float ndl=max(dot(N,sun),0.);
        float glint=max(dot(R,sun),0.);
        float rim=pow(1.-nv,3.);
        float sky=smoothstep(-.31,.59,R.y);
        float shade=.68+.32*smoothstep(-.58,-.145,vP.y);
        vec3 ambient=mix(vec3(.29,.34,.40),vec3(.87,.93,1.),.50+.50*N.y);
        vec3 base=vFinish.rgb*(1.+.22*grainValue);
        vec3 c=base*(ambient*shade+warm*.74*ndl)*(.80+.2*warm.b);
        // Cool sky stripe on bevels and a warm highlight that follows the roll.
        vec3 env=mix(vec3(.016,.021,.029),vec3(.51,.71,.89),sky);
        c+=env*(.018+.18*metal*metal+.16*rim)*(.93+.08*grainValue);
        c+=warm*(.046*pow(glint,12.)+(.078+.62*metal)*pow(glint,33.+125.*metal));
        c+=vec3(.28,.64,.76)*.008*smoothstep(-.34,-.14,vP.y);
        if(vFinish.a>2.5){
          float lamp=clamp(boost*4.-(vFinish.a-3.),0.,1.);
          vec3 glass=vec3(.024,.018,.015)+env*(.04+.17*rim);
          c=mix(glass,vFinish.rgb,sqrt(lamp))+.08*rim*lamp;
        }else if(vFinish.a>1.5)c=vFinish.rgb;
        gl_FragColor=vec4(c,1.);
        #include <colorspace_fragment>
      }`
  })
}

// One static print on each outboard instrument. The needle and the hub are
// independent 3D parts; no per-frame uploads are needed for the dial faces.
export function standby(dash,side,box,disc,screw){
  const x=.79*side,y=-.35,z=-.988
  const load=side<0,min=load?-4:-100,max=load?10:100
  const canvas=document.createElement('canvas')
  canvas.width=canvas.height=384
  const c=canvas.getContext('2d')
  c.translate(192,192)
  const face=c.createRadialGradient(8,16,42,0,0,193)
  face.addColorStop(0,'#1d2a34');face.addColorStop(.8,'#0e1822');face.addColorStop(1,'#03060b')
  c.fillStyle=face;c.fillRect(-192,-192,384,384)
  const angle=n=>(n-min)/(max-min)*4.80-2.40
  const steps=load?56:40
  c.textAlign='center';c.textBaseline='middle'
  c.font='bold 28px Menlo,monospace'
  c.shadowColor='#83ecff85';c.shadowBlur=6
  for(let i=0;i<=steps;i++){
    const value=min+(max-min)*i/steps
    const major=i%(load?4:5)===0
    const a=angle(value)
    c.save();c.rotate(a)
    c.fillStyle=load&&(value< -2||value>7)?'#ffac53':'#e6f5f7'
    c.fillRect(major?-2.7:-1.4,-175,major?5.4:2.8,major?27:12)
    c.restore()
    if(major&&(!load||!(i%8))){
      c.fillStyle='#e8f1f3';c.fillText(value.toFixed(0),120*Math.sin(a),-120*Math.cos(a))
    }
  }
  c.fillStyle='#ffd59a';c.fillText(load?'G':'M/S',0,86)
  c.font='600 19px Menlo,monospace';c.fillStyle='#a8c3ca';c.fillText(load?'LOAD':'CLIMB',0,132)
  c.shadowBlur=0
  const sheen=c.createLinearGradient(-95,-142,85,165)
  sheen.addColorStop(0,'#b6efff25');sheen.addColorStop(.43,'#9ae4ff08');sheen.addColorStop(.44,'#88bfff00')
  c.fillStyle=sheen;c.fillRect(-192,-192,384,384)
  const texture=new T.CanvasTexture(canvas)
  texture.colorSpace=T.SRGBColorSpace
  const plate=new T.Mesh(new T.CircleGeometry(.081,56),new T.MeshBasicMaterial({map:texture}))
  plate.position.set(x,y,z+.001);dash.add(plate)
  box(x,y,-1.045,.215,.225,.066,1,.018)
  for(const i of [-1,1])for(const j of [-1,1])screw(x+i*.088,y+j*.09,-1.010)
  for(const [r,d,m] of [[.102,-.022,3],[.098,-.018,2],[.094,-.014,0],[.087,-.010,5],[.085,-.007,3]]){
    disc(x,y,z+d,r,.012,m,48)
  }
  const needle=new T.Group()
  needle.position.set(x,y,z+.005);dash.add(needle)
  needle.add(box(0,.023,0,.0043,.092,.003,8))
  needle.add(box(0,.066,.0003,.0046,.016,.003,10))
  needle.add(box(0,-.015,.0003,.012,.012,.003,6))
  needle.add(disc(0,0,.004,.010,.006,2))
  needle.add(disc(0,0,.008,.006,.003,3))
  return {needle,point(value){needle.rotation.z=-angle(T.MathUtils.clamp(value,min,max))}}
}

// The combiner's polished perimeter can catch the sun. Keep central glass
// transmission high, especially in the two low-sun environments.
export function optics(sun,boost={value:0}){
  return new T.ShaderMaterial({
    transparent:true,depthWrite:false,
    uniforms:{sun:{value:sun.position},warm:{value:sun.color},boost},
    vertexShader:`
      varying vec3 vP;
      varying vec2 glassXY;
      varying float edge;
      void main(){
        glassXY=position.xy;
        edge=1.-abs(normal.z);
        vP=(modelViewMatrix*vec4(position,1.)).xyz;
        gl_Position=projectionMatrix*vec4(vP,1.);
      }`,
    fragmentShader:`
      uniform vec3 sun,warm;
      uniform float boost;
      varying vec3 vP;
      varying vec2 glassXY;
      varying float edge;
      void main(){
        vec3 ray=normalize(vP);
        float shine=pow(max(0.,dot(ray,sun)),38.);
        float band=smoothstep(.045,.052,glassXY.y+glassXY.x*.39-.085*sun.x);
        float mask=smoothstep(.13,.29,abs(glassXY.x));
        vec3 tint=mix(vec3(.067,.51,.46),vec3(.46,.79,.92),band*.7+edge*.3);
        float alpha=.037+.028*mask+.021*band+.035*shine+.26*edge;
        // Faint reflections of the paired lamps at the foot of the glass.
        vec2 lamp=vec2(abs(glassXY.x)-.213,(glassXY.y+.123)*2.6);
        float spill=boost*(1.-smoothstep(.009,.065,length(lamp)));
        vec3 coating=mix(mix(tint,warm,.6*shine),vec3(1.,.39,.07),spill);
        gl_FragColor=vec4(coating,alpha+.093*spill);
        #include <colorspace_fragment>
      }`
  })
}

export function placard(dash,box,screw){
  const c=document.createElement('canvas')
  c.width=512;c.height=72
  const ink=c.getContext('2d')
  ink.fillStyle='#11202c';ink.fillRect(0,0,512,72)
  ink.textAlign='center';ink.font='italic 900 51px Helvetica Neue,Arial,sans-serif'
  ink.fillStyle='#e1e9ee';ink.fillText('SKYARC',147,55,240)
  ink.fillStyle='#ffab41';ink.fillRect(281,13,6,47)
  ink.fillStyle='#b6cbd2';ink.font='bold 48px Menlo,monospace';ink.fillText('SA-07',391,54)
  const stamp=new T.CanvasTexture(c)
  stamp.colorSpace=T.SRGBColorSpace
  const plate=new T.Mesh(new T.PlaneGeometry(.233,.033),new T.MeshBasicMaterial({map:stamp}))
  plate.position.set(0,-.562,-.988);dash.add(plate)
  box(0,-.564,-1.041,.79,.076,.089,0,.018)
  box(0,-.562,-.996,.3,.043,.014,2,.006)
  for(const side of [-1,1]){
    screw(.134*side,-.562,-.988)
    box(side*.261,-.561,-.995,.182,.047,.011,3,.004)
    for(let k=0;k<18;k++)box(side*(.179+k*.0096),-.561,-.987,.004,.04,.009,1).rotation.z=side*.19
    screw(.37*side,-.561,-.994)
  }
}
