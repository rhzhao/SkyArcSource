p='src/model.js'
s=open(p).read()
s="import {fittings,lettering} from './airframe.js'\n"+s
s=s.replace('attribute vec4 paint;','''attribute vec4 paint;
uniform vec3 uStick;''').replace(' vLocal=position; vP=(modelMatrix*vec4(position,1.)).xyz;', ''' vLocal=position;
 vec3 p=position;
 float side=sign(p.x),w=abs(p.x);
 if(w>2.23&&abs(p.y)<.4){
   float edge=4.52-(w-1.33)*.17,hinge=edge-(1.-.112*(w-1.3))*1.97;
   if(p.z<edge+.15)p.y+=max(0.,p.z-hinge)*(.16*side*uStick.x-.082*uStick.z);
   else if(p.z>5.3)p.y+=max(0.,p.z-5.3-(w-1.3)*.352)*uStick.y*.19;
 }
 vP=(modelMatrix*vec4(p,1.)).xyz;''')
s=s.replace('uniform float uHeat;', '''uniform float uHeat;
uniform sampler2D uLetters;
vec3 label(vec3 base,vec2 uv,float row){
  if(min(uv.x,uv.y)<.0||max(uv.x,uv.y)>1.)return base;
  vec4 ink=texture2D(uLetters,vec2(uv.x,(uv.y+row)*.5));
  return mix(base,ink.rgb,ink.a*.95);
}
float edgeBox(vec2 p,vec2 size,float r){
  vec2 t=abs(p)-size+r;
  float d=min(max(t.x,t.y),0.)+length(max(t,0.))-r;
  return 1.-smoothstep(.004,.004+max(.002,fwidth(d)),abs(d));
}''')
a=s.index('  float seam=');b=s.index('  float fres=',a)
s=s[:a]+'''  float seam=0.;
  if(vC.a<2.5){
    vec2 uv=vec2((s+p.y*.7)*1.54+.29,z*.76+.11);
    if(s>2.09&&p.y<.45){
      float t=clamp((s-1.24)/6.43,0.,1.);
      float chord=(z+4.30-t*5.97)/(8.82-7.*t);
      uv=vec2(t*6.1+.22,chord*4.37+.13);
      if(z>4.72)uv=vec2(s*1.83,(z-.52*s)*1.33);
      float access=edgeBox(vec2(s-3.02,z-1.21),vec2(.29,.43),.056);
      seam+=access*.45;
      seam+=.34*edgeBox(vec2(s-5.05,z-2.33),vec2(.26,.21),.068);
      seam+=.28*band(uv.y*2.,.006)*step(.79,chord);
      if(p.y>-.19&&z<3.9){
        vec2 tag=vec2((s-4.1)/1.91,(2.476-z)/.53)+.5;
        if(p.x<0.)tag.x=1.-tag.x;
        albedo=label(albedo,tag,0.);
      }
    }else if(s>1.88&&p.y>1.35){
      uv=vec2(p.y*1.82+.47,(z-.55*p.y)*1.053+.16);
      albedo=label(albedo,vec2((5.16-z)*sign(p.x)/1.67,(p.y-2.895)/.47)+.5,1.);
    }else if(z< -3.8&&s>.34){
      albedo=label(albedo,vec2((-6.4-z)*sign(p.x)/1.83,(p.y-.32)/.354)+.5,1.);
      seam+=.31*edgeBox(vec2(z+7.78,p.y-.18),vec2(.219,.114),.039);
    }
    float line=max(band(uv.x,.0029),band(uv.y,.0033));
    float rivet=band(uv.x+.028,.009)*band(uv.y*10.,.071)+band(uv.y+.022,.008)*band(uv.x*13.,.068);
    seam+=.18*line+.33*rivet;
    float pixels=max(fwidth(uv.x),fwidth(uv.y));
    seam*=1.-smoothstep(.046,.21,pixels);
    albedo*=1.-seam;
    albedo*=.947+.098*noise(uv*.35)+.085*(noise(floor(uv)*.21)-.47);
    albedo+=.051*(noise(vLocal.xz*1.56)-.51);
    albedo+=.034*band(uv.y+.009,.005);
  }
''' +s[b:]
s=s.replace('  float sky=.52', '''  if(glass>.5||metal>.5&&z>5.49&&nv<.45)reflection=bounce(vP,R,reflection);
  float sky=.52''')
s=s.replace('  colour=mix(colour,reflection,.04+.16*metal+.245*fres);','''  float gloss=pow(H,412.)*.36+pow(H,29.)*.074;
  colour+=lit*uRadiance*gloss;
  colour=mix(colour,reflection,.062+.245*metal+.36*fres);
  if(metal>.5&&z>5.41&&s<1.87){
    float hot=smoothstep(5.52,7.08,z);
    colour*=mix(vec3(.879,.91,1.),vec3(1.16,.943,.793),hot);
    colour+=.103*(noise(vec2(atan(p.y,s-1.),p.z)*vec2(.14,.81))-.51);
  }''')
a=s.index('    vec3 tint=');b=s.index('  }else if(vC.a>4.5',a)
s=s[:a]+'''    vec3 tint=mix(vec3(.012,.051,.066),vec3(.09,.198,.23),sky);
    vec3 coating=mix(vec3(.64,.861,.91),vec3(1.18,.797,.435),smoothstep(.065,.7,fres+.26*(R.y+.4)));
    colour=mix(tint,reflection*coating,.42+.54*fres);
    colour+=lit*uWarm*(spec*.87+pow(sat(dot(R,L)),62.));
    colour+=vec3(.33,.163,.054)*pow(1.-abs(R.y),8.);
    colour+=vec3(.09,.14,.184)*noise(R.xy*.57)*smoothstep(.05,.22,R.y);
''' + s[b:]
s=s.replace('  }else if(vC.a>3.5&&vC.a<4.5){','''    float angle=atan(p.y,s-1.);
    colour*=.68+.32*abs(cos(angle*19.+radius*2.))*smoothstep(.29,.9,radius);
    colour+=vec3(.63,.176,.04)*exp(-abs(radius-.77)*37.);
  }else if(vC.a>5.5){
    colour=albedo*(.55+2.1*step(.925,fract(uTime*.94)));
  }else if(vC.a>3.5&&vC.a<4.5){''')
s=s.replace('  gl_FragColor=vec4(colour,1.);','  gl_FragColor=vec4(colour,glass>.5?.49+.49*fres:1.);')
s=s.replace('export class Plane {','''function splitGlass(hull){
  const paint=hull.attributes.paint,ix=hull.index.array
  const panes=[],solid=[]
  for(let i=0;i<ix.length;i+=3){
    const a=ix[i],b=ix[i+1],c=ix[i+2]
    const part=Math.abs(paint.getW(a)-3)<.3?panes:solid
    part.push(a,b,c)
  }
  const glass=new T.BufferGeometry()
  glass.attributes={...hull.attributes}
  glass.setIndex(panes);hull.setIndex(solid)
  return glass
}
export class Plane {''')
s=s.replace('    const m=this.material=light.material(vertex,fragment,{uHeat:{value:.5}})\n    this.model=new T.Mesh(convert(arc),m)', '''    const uniforms={uHeat:{value:.5},uStick:{value:new T.Vector3()},uLetters:{value:lettering()}}
    const m=this.material=light.material(vertex,fragment,uniforms)
    const hull=convert(arc),window=splitGlass(hull)
    this.model=new T.Mesh(hull,m)
    const glazing=new T.Mesh(window,light.material(vertex,fragment,uniforms,{transparent:true,depthWrite:false,side:T.DoubleSide,forceSinglePass:true}))
    glazing.renderOrder=6
    this.details=new T.Mesh(fittings(),m)
    this.details.layers.enable(1)
    this.vectors=new T.Group();this.vectors.visible=false
    for(const side of [-1,1]){
      const a=new T.ArrowHelper(new T.Vector3(0,1,0),new T.Vector3(side*4,.1,.4),3.6,0x52e4d5,.8,.37)
      this.vectors.add(a)
    }
    this.drag=new T.ArrowHelper(new T.Vector3(0,0,1),new T.Vector3(0,.51,6.45),4,0xffb22f,.72,.42)
    this.vectors.add(this.drag)
    this.root.add(glazing,this.details,this.vectors)''')
s=s.replace('    this.material.uniforms.uHeat.value=heat','''    this.material.uniforms.uHeat.value=heat
    this.material.uniforms.uStick.value.set(f.stickRoll,f.stickPitch,+f.airbrake)
    if(this.vectors.visible){
      for(let i=0;i<2;i++){
        const arrow=this.vectors.children[i]
        arrow.setLength(.45+Math.min(6,Math.abs(f.load)*2.73),.59,.32)
        arrow.rotation.z=f.load<0?Math.PI:0
      }
      this.drag.setLength(.6+Math.min(7,f.speed*f.speed*.00012*(1+f.gear+3*f.airbrake)),.65,.34)
    }''')
open(p,'w').write(s)
