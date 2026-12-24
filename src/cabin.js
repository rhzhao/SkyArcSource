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

// Flight stabilisation, gear down, brake, gear in transition.
export const statusLenses=[0x78efce,0x94ffc5,0xffba41,0xffb24c].map((color,i)=>
  finishes.push({color:new T.Color(color),finish:7+i})-1)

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
    uniforms:{sun:{value:sun.position},warm:{value:sun.color},grain:{value:map},boost:{value:0},
      up:{value:new T.Vector3(0,1,0)},veil:{value:0},state:{value:new T.Vector4()}},
    vertexShader:`
      attribute vec4 finish;
      varying vec4 vFinish;
      varying vec3 vN,vP,local;
      varying vec2 vUv;
      void main(){
        vec4 p=vec4(position,1.);
        vec3 n=normal;
        #ifdef USE_INSTANCING
          mat3 m=mat3(instanceMatrix);
          n=m*(n/vec3(dot(m[0],m[0]),dot(m[1],m[1]),dot(m[2],m[2])));
          p=instanceMatrix*p;
        #endif
        local=p.xyz;
        vN=normalMatrix*n;
        vP=(modelViewMatrix*p).xyz;
        vFinish=finish;
        vUv=uv;
        gl_Position=projectionMatrix*vec4(vP,1.);
      }`,
    fragmentShader:`
      uniform vec3 sun,warm;
      uniform vec3 up;
      uniform float veil;
      uniform vec4 state;
      uniform sampler2D grain;
      uniform float boost;
      varying vec4 vFinish;
      varying vec3 vN,vP,local;
      varying vec2 vUv;
      void main(){
        vec3 V=normalize(-vP),N=normalize(vN),R=reflect(-V,N);
        float metal=min(1.,vFinish.a);
        float grainValue=texture2D(grain,vUv).r-.5;
        float nv=clamp(dot(N,V),0.,1.);
        float ndl=max(dot(N,sun),0.);
        float glint=max(dot(R,sun),0.);
        float rim=pow(1.-nv,3.);
        float altitude=dot(up,R);
        float sky=smoothstep(-.16,.43,altitude);
        float shade=.63+.37*smoothstep(-.65,-.145,vP.y);
        float exposure=.71+.29*warm.b;
        float sunlight=(1.-veil*.82)*exposure;
        vec3 ambient=mix(vec3(.29,.34,.40),vec3(.87,.93,1.),
          .50+.35*N.y+.15*dot(N,up));
        vec3 base=vFinish.rgb*(1.+.22*grainValue);
        vec3 c=base*(ambient*shade*exposure+warm*.74*ndl*sunlight);
        // Recesses and a little indirect display light on the facing keys.
        vec2 d=vec2(abs(local.x),local.y);
        d-=d.x>.225?vec2(.45,-.377):vec2(0.,-.363);
        float lip=max(abs(d.x)-.181,abs(d.y)-.125);
        float around=(1.-smoothstep(.0,.045,abs(lip)))*smoothstep(.93,.97,-local.z);
        c*=1.-.21*around-.12*(1.-smoothstep(0.,.046,abs(local.y+.18)));
        c+=vec3(.003,.015,.020)*around*(.54+.46*metal);
        // Cool sky stripe on bevels and a warm highlight that follows the roll.
        vec3 env=mix(vec3(.016,.021,.029),vec3(.51,.71,.89),sky);
        c+=env*(.018+.18*metal*metal+.16*rim)*(.93+.08*grainValue);
        float horizon=1.-smoothstep(.0,.105,abs(altitude));
        float brush=texture2D(grain,vUv*vec2(.23,4.7)).r-.5;
        c+=warm*sunlight*(.046*pow(glint,12.)+(.078+.62*metal)*pow(glint,33.+125.*metal));
        c+=metal*metal*(horizon*.066*warm+vec3(.063*brush));
        c=mix(c,vec3(.42,.59,.74),.022*veil);
        c+=vec3(.28,.64,.76)*.008*smoothstep(-.34,-.14,vP.y);
        if(vFinish.a>6.5){
          float value=vFinish.a<7.5?state.x:vFinish.a<8.5?state.y:vFinish.a<9.5?state.z:state.w;
          c=mix(vec3(.012,.024,.033),vFinish.rgb,value);
        }else if(vFinish.a>2.5){
          float lamp=clamp(boost*4.-(vFinish.a-3.),0.,1.);
          vec3 glass=vec3(.024,.018,.015)+env*(.04+.17*rim);
          c=mix(glass,vFinish.rgb,sqrt(lamp))+.08*rim*lamp;
        }else if(vFinish.a>1.5)c=vFinish.rgb;
        gl_FragColor=vec4(c,1.);
        #include <colorspace_fragment>
      }`
  })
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
