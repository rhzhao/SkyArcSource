import * as T from 'three'

export const planeStyles=Object.freeze(['琥珀 07','极光 21','赤焰 86'])

// Reuse the padded registration atlas when a new paint scheme is selected.
export function lettering(style=0,atlas){
  const c=atlas?.image??document.createElement('canvas')
  c.width=c.height=1024
  const g=c.getContext('2d')
  const navy=style?'#f5f9ff':'#112338',saffron=['#ff7512','#f6c370','#fcbb28'][style]
  function slash(x,y,w,h,colour){
    g.fillStyle=colour
    g.beginPath()
    g.moveTo(x,y);g.lineTo(x+w,y)
    g.lineTo(x+w-h*.27,y+h);g.lineTo(x-h*.27,y+h);g.fill()
  }
  g.textAlign='center'
  g.fillStyle=navy
  g.font='italic 900 192px Helvetica Neue, Arial, sans-serif'
  g.fillText('SKYARC',512,184,945)
  slash(82,207,704,15,navy)
  slash(799,207,92,15,saffron)
  slash(904,207,47,15,saffron)
  g.fillStyle=navy
  g.font='bold 183px Menlo, monospace'
  g.fillText(['SA-07','NO. 21','R / 86'][style],550,450,766)
  slash(115,317,47,133,saffron)
  slash(174,317,22,133,navy)
  g.fillStyle='#eff7fa'
  g.font='bold italic 201px Helvetica Neue, Arial, sans-serif'
  g.fillText(['07','21','86'][style],516,704,481)
  slash(677,563,45,140,saffron)
  slash(349,563,25,140,saffron)
  g.fillStyle=navy
  g.font='bold 103px Menlo, monospace'
  g.fillText(['SKYARC','AURORA','RACING'][style],538,906,808)
  slash(147,938,732,12,navy)
  slash(121,826,57,83,saffron)
  const t=atlas??new T.CanvasTexture(c)
  t.needsUpdate=true
  t.flipY=false;t.anisotropy=4
  return t
}

// The curves are in the original model coordinates, independent of view,
// roll, LOD, or flap movement. Filter narrow outlines over one screen pixel.
export const paintScheme=`
uniform float uStyle;
float stroke(float d,float radius){
  float aa=max(.0007,fwidth(d)*.59);
  return 1.-smoothstep(radius-aa,radius+aa,abs(d));
}
float checks(vec2 p){
  vec2 wave=sin(p*3.14159265);
  vec2 filterWidth=max(vec2(.01),fwidth(wave)*.59);
  vec2 k=smoothstep(-filterWidth,filterWidth,wave);
  return k.x+k.y-2.*k.x*k.y;
}
vec3 racingPaint(vec3 p,vec3 old){
  if(uStyle<.5)return old;
  float s=abs(p.x),y=p.y,z=p.z;
  bool wing=s>2.07&&y<.42;
  bool fin=y>.69&&s>1.69;
  bool tail=z>4.59&&wing;
  vec3 snow=vec3(.96,.97,.935),coal=vec3(.029,.043,.064);
  vec3 gold=vec3(1.,.687,.237);
  vec3 c;
  if(uStyle<1.5){
    vec3 ocean=vec3(.015,.085,.213),surf=vec3(.026,.695,.667);
    c=mix(ocean,vec3(.04,.286,.461),smoothstep(.05,.81,abs(y)));
    if(wing){
      float u=tail?s-3.2:s-4.14;
      float curve=tail?5.88+.62*u:1.094+.744*u-.079*u*u;
      float ribbon=z-curve;
      float w=tail?.212:.363+.131*cos(u*.67);
      c=mix(ocean,vec3(.021,.208,.389),smoothstep(2.,7.4,s));
      c=mix(c,surf,stroke(ribbon,w));
      c=mix(c,snow,stroke(ribbon+w*.62,w*.116));
      c=mix(c,gold,stroke(ribbon-w-.095,.027));
      c=mix(c,surf,smoothstep(tail?3.91:7.,tail?3.96:7.051,s));
      c=mix(c,gold,stroke(s-(tail?3.87:6.941),.041));
    }else if(fin){
      float arc=y-1.263-.25*(z-4.35)+.105*(z-4.35)*(z-4.35);
      c=mix(ocean,surf,1.-smoothstep(-.04,.04,arc));
      c=mix(c,gold,stroke(arc-.178,.057));
      c=mix(c,snow,stroke(arc+.052,.068));
      c=mix(c,surf,smoothstep(3.151,3.209,y));
    }else{
      float sweep=y-.028-.104*sin(.836*z)-.026*z;
      c=mix(c,surf,1.-smoothstep(-.009,.013,sweep));
      c=mix(c,gold,stroke(sweep-.057,.023));
      c=mix(c,snow,stroke(sweep+.157,.038));
      c=mix(c,surf,stroke(s-.198-.036*sin(.84*z),.059)*smoothstep(.51,.8,y));
    }
  }else{
    vec3 cherry=vec3(.784,.041,.076);
    c=mix(vec3(.436,.018,.054),cherry,smoothstep(-.56,.47,y));
    if(wing){
      float k=tail?s+.273*(z-6.2):s+.353*(z-2.);
      float lane=k-(tail?3.74:6.3);
      float w=tail?.248:.471;
      c=mix(cherry,coal,smoothstep(-.02,.01,lane+w+.13));
      float flag=checks(vec2(lane,z-.35*s)/(w*.5));
      c=mix(c,mix(coal,snow,flag),stroke(lane,w));
      c=mix(c,gold,stroke(lane+w+.128,.026));
      c=mix(c,cherry,smoothstep(w+.132,w+.157,lane));
      c=mix(c,snow,stroke(lane-w-.177,.051));
      if(!tail)c=mix(c,coal,stroke(z+3.791-.86*(s-1.04),.146));
    }else if(fin){
      float bar=y-.985-.118*(z-4.52);
      c=mix(coal,cherry,smoothstep(1.21,1.31,y));
      c=mix(c,mix(snow,coal,checks(vec2(z,bar)*6.)),stroke(bar,.315));
      c=mix(c,gold,stroke(bar-.37,.019));
      c=mix(c,coal,smoothstep(3.141,3.181,y));
    }else{
      float bandY=y+.122-.093*sin(z*.812);
      c=mix(c,coal,1.-smoothstep(-.02,.012,bandY));
      c=mix(c,snow,stroke(bandY-.032,.031));
      float spine=s-.086;
      float top=smoothstep(.34,.73,y);
      c=mix(c,coal,top*stroke(spine,.243));
      c=mix(c,snow,top*stroke(spine-.311,.037));
      c=mix(c,gold,top*stroke(spine-.193,.017));
    }
  }
  return c;
}`
