import * as T from 'three'

// Static world-space radiance cache. The near field has 4 m roof columns
// and 16 m probes. The final band covers all 32 km of mountainous terrain.
const x0=512,z0=-5632,w=1024,h=3456,pw=w/4,ph=h/4
const layers=[4,32,104],rows=layers.length*ph+pw
const byte=x=>Math.round(Math.min(255,Math.max(0,x*255)))
const encode=y=>byte(Math.sqrt(Math.max(0,y)/768))
const height=a=>a*a*(768/65025)
const texture=(bytes,width,height,filter)=>{
  const t=new T.DataTexture(bytes,width,height,T.RGBAFormat)
  t.minFilter=t.magFilter=filter;t.needsUpdate=true
  return t
}

// Use the final instance transforms and facade colours, not collider boxes.
// Skip tiny fittings and tilted roofs that would create spurious tall walls.
export function roofField(groups){
  const a=new Uint8Array(w*h*4)
  let objects=0,cells=0
  for(const group of groups)group.traverse(m=>{
    if(!m.isInstancedMesh||!m.instanceColor)return
    const mat=m.instanceMatrix.array,col=m.instanceColor.array
    for(let i=0;i<m.count;i++){
      const k=i*16
      const tall=mat[k+5]
      if(tall<2.7||Math.abs(mat[k+1])+Math.abs(mat[k+9])>.04)continue
      const rw=Math.hypot(mat[k],mat[k+2])*.5,rd=Math.hypot(mat[k+8],mat[k+10])*.5
      if(Math.min(rw,rd)<1.68)continue
      const c=mat[k]/(2*rw),s=-mat[k+2]/(2*rw)
      const x=(mat[k+12]-x0)*.25-.5,z=(mat[k+14]-z0)*.25-.5
      const u=(Math.abs(c)*rw+Math.abs(s)*rd)*.25,v=(Math.abs(s)*rw+Math.abs(c)*rd)*.25
      const top=encode(mat[k+13]+tall*.5)
      const circular=/drum|tank|cone|dome/.test(m.name)
      if(!top)continue
      objects++
      for(let b=Math.max(0,Math.ceil(z-v));b<=Math.min(h-1,z+v);b++)
        for(let j=Math.max(0,Math.ceil(x-u));j<=Math.min(w-1,x+u);j++){
          const du=4*((j-x)*c-(b-z)*s)/rw,dv=4*((j-x)*s+(b-z)*c)/rd
          if(circular?du*du+dv*dv>1:Math.max(Math.abs(du),Math.abs(dv))>1)continue
          const n=(j+b*w)*4
          if(top<=a[n+3])continue
          if(!a[n+3])cells++
          a[n]=byte(col[i*3]);a[n+1]=byte(col[i*3+1]);a[n+2]=byte(col[i*3+2]);a[n+3]=top
        }
    }
  })
  return {bytes:a,objects,cells}
}

// A diffuse receiver sees the ground and a ring of horizon sectors. Each
// sector returns the albedo of the most obstructing surface plus the cosine
// weighted solid angle it covers. Store linear coefficients, then relight
// the bounce at draw time as the sun, haze and time of day change.
function bake(out,ground,roof=null){
  const local=!!roof,depth=local?ph:pw,step=local?16:128
  const terrain=new Float32Array(depth*pw),tops=new Float32Array(depth*pw)
  const tint=new Uint8Array(depth*pw*3)
  for(let y=0,i=0;y<depth;y++)for(let x=0;x<pw;x++,i++){
    const alt=ground((local?x0:-16384)+(x+.5)*step,(local?z0:-16384)+(y+.5)*step)
    terrain[i]=tops[i]=Math.max(0,alt)
    const at=3*i
    let roofIndex=-1
    if(local){
      for(let b=0;b<4;b++){
        let p=(4*x+(4*y+b)*w)*4
        for(let j=0;j<4;j++,p+=4)if(roof[p+3]&&height(roof[p+3])>tops[i]){
          tops[i]=height(roof[p+3]);roofIndex=p
        }
      }
    }
    if(roofIndex>=0){
      for(let k=0;k<3;k++)tint[at+k]=roof[roofIndex+k]
    }else{
      const groundTint=alt<0?[22,106,131]:alt<8?[191,155,101]:
        alt>1400?[188,199,214]:alt>680?[105,99,93]:[58,96,53]
      tint.set(groundTint,at)
    }
  }
  const raySteps=[]
  for(let k=0;k<12;k++){
    const angle=k*Math.PI/6+.097
    for(const d of [1,1.8,3,5,8,13,21]){
      raySteps.push(Math.round(Math.cos(angle)*d),Math.round(Math.sin(angle)*d),1/(d*step))
    }
  }
  for(let l=0;l<(local?layers.length:1);l++){
    let dest=(local?l:3)*ph*pw*4
    for(let y=0,i=0;y<depth;y++)for(let x=0;x<pw;x++,i++,dest+=4){
      const origin=terrain[i]+(local?layers[l]:9)
      let total=0,r=0,g=0,b=0
      for(let sector=0;sector<12;sector++){
        let high=0,at=0
        for(let j=21*sector,end=j+21;j<end;j+=3){
          const u=x+raySteps[j],v=y+raySteps[j+1]
          if(u<0||v<0||u>=pw||v>=depth)break
          const hit=u+v*pw,slope=(tops[hit]-origin)*raySteps[j+2]
          if(slope>high){high=slope;at=3*hit}
        }
        const blockage=high/Math.sqrt(1+high*high)
        total+=blockage
        const groundWeight=(1-blockage)*.49
        const near=3*(i%pw===0||i%pw===pw-1?i:i+(sector<3||sector>8?1:-1))
        r+=blockage*tint[at]+groundWeight*tint[near]
        g+=blockage*tint[at+1]+groundWeight*tint[near+1]
        b+=blockage*tint[at+2]+groundWeight*tint[near+2]
      }
      out[dest]=Math.round(r/12);out[dest+1]=Math.round(g/12);out[dest+2]=Math.round(b/12)
      out[dest+3]=byte(total/12)
    }
  }
}
export function buildRadiance(light,ground,groups){
  if(!light.u.uRoofField)return
  const field=roofField(groups),indirect=new Uint8Array(pw*rows*4)
  bake(indirect,ground,field.bytes)
  bake(indirect,ground)
  light.u.uRoofField.value=texture(field.bytes,w,h,T.NearestFilter)
  light.u.uIrradiance.value=texture(indirect,pw,rows,T.LinearFilter)
  light.u.uHasField.value=1
  return {objects:field.objects,cells:field.cells,bytes:field.bytes.length+indirect.length,probes:pw*rows}
}

export const radianceGLSL=`
uniform sampler2D uRoofField,uIrradiance;
uniform float uGI,uHasField;
vec2 roofUV(vec2 xz){return (xz-vec2(512.,-5632.))/vec2(4096.,13824.);}
vec4 columnAt(vec2 xz){
  vec4 c=textureLod(uRoofField,roofUV(xz),0.);
  c.w*=c.w*768.;
  return c;
}
vec4 nearProbe(vec2 uv,float band){
  return textureLod(uIrradiance,vec2(uv.x,(clamp(uv.y*864.,.5,863.5)+864.*band)/2848.),0.);
}
vec3 diffuseGI(vec3 p,vec3 n,vec3 ambient){
  if(uGI<.5||uHasField<.5)return ambient;
  vec2 q=p.xz+7.*n.xz;
  vec2 uv=roofUV(q),wall=min(uv,1.-uv)*vec2(4096.,13824.);
  vec2 farUV=clamp(q/32768.+.5,.002,.998);
  vec4 field=textureLod(uIrradiance,vec2(farUV.x,(2592.+farUV.y*256.)/2848.),0.);
  float above=max(0.,p.y-max(0.,altitude(q)));
  float detail=smoothstep(0.,88.,min(wall.x,wall.y))*(1.-smoothstep(104.,216.,above));
  if(detail>0.){
    float band=above<=32.?0.:1.;
    vec4 local=mix(nearProbe(uv,band),nearProbe(uv,band+1.),
      band<.5?smoothstep(4.,32.,above):smoothstep(32.,104.,above));
    field=mix(field,local,detail);
  }
  float fade=1.-smoothstep(110.,790.,above);
  float enclosed=field.a*fade;
  vec3 reflected=field.rgb*(.22+.78*uWarm)*(.53+.55*uSun.y);
  return ambient*(1.-enclosed*(.48-.13*n.y))+reflected*fade*(.53-.22*n.y);
}

// Single specular ray in world space. Roof samples can see buildings
// outside the camera frustum. Escape the source cell first, then refine
// the first crossing of the ray and a solid column.
vec4 traceBlocks(vec3 start,vec3 ray){
  if(uTrace<.5||uHasField<.5||start.y>780.)return vec4(0.);
  vec2 uv=roofUV(start.xz);
  if(any(lessThan(uv,vec2(0.)))||any(greaterThan(uv,vec2(1.))))return vec4(0.);
  float lo=0.,t=2.3;
  bool freeSpace=columnAt(start.xz).w<start.y-.4;
  for(int j=0;j<34;j++){
    vec3 p=start+t*ray;
    vec2 st=roofUV(p.xz);
    if(any(lessThan(st,vec2(0.)))||any(greaterThan(st,vec2(1.)))||p.y<.17||p.y>780.)break;
    vec4 a=columnAt(p.xz);
    if(p.y>a.w)freeSpace=true;
    else if(freeSpace){
      for(int b=0;b<4;b++){
        float mid=.5*(t+lo);
        vec3 q=start+ray*mid;
        vec4 trial=columnAt(q.xz);
        if(q.y<=trial.w){t=mid;a=trial;}else lo=mid;
      }
      p=start+ray*t;
      vec2 slope=vec2(columnAt(p.xz-vec2(4.,0.)).w-columnAt(p.xz+vec2(4.,0.)).w,
                       columnAt(p.xz-vec2(0.,4.)).w-columnAt(p.xz+vec2(0.,4.)).w);
      vec3 n=abs(a.w-p.y)<1.?vec3(0.,1.,0.):normalize(vec3(slope.x,.01,slope.y)-.05*ray);
      float sun=max(0.,dot(n,uSun));
      vec3 c=a.rgb*(vec3(.52,.59,.68)+uWarm*.68*sun);
      if(n.y<.5){
        float stripe=abs(fract(p.y*.265)-.5);
        float glass=smoothstep(.08,.33,stripe)*(1.-smoothstep(24.,118.,t));
        c=mix(c,.45*c+.24*uHorizon,glass);
      }
      return vec4(mix(c,uHorizon,.076+.22*smoothstep(42.,430.,t)),1.-smoothstep(192.,485.,t));
    }
    lo=t;t+=3.25+.086*t;
  }
  return vec4(0.);
}
vec3 reflectedCity(vec3 p,vec3 n,vec3 ray,vec3 sky){
  if(uTrace<.5||distance(p,cameraPosition)>1250.)return sky;
  vec4 hit=traceBlocks(p+2.45*n,ray);
  return mix(sky,hit.rgb,.88*hit.a*(1.-smoothstep(670.,1250.,distance(p,cameraPosition))));
}
`
