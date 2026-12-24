def change(file,*changes):
  path='src/'+file
  s=open(path).read()
  for a,b in changes:
    if a not in s: print('missing',file,a)
    s=s.replace(a,b)
  open(path,'w').write(s)
change('lighting.js',
 ('this.u={uTime','this.u={uShadowOn:{value:0},uLightMatrix:{value:new T.Matrix4()},uOcclusion:{value:null},uTime'),
 ('float planeShadow(vec3 p){','''uniform sampler2D uOcclusion;
uniform float uShadowOn;
uniform mat4 uLightMatrix;
float castShadow(vec3 p){
  if(uShadowOn<.5)return 0.;
  vec3 l=(uLightMatrix*vec4(p,1.)).xyz*.5+.5;
  if(any(greaterThan(abs(l-.5),vec3(.497))))return 0.;
  float shade=0.;
  for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++){
    float front=texture2D(uOcclusion,l.xy+vec2(float(i),float(j))*.00138).r;
    shade+=smoothstep(.00085,.0023,l.z-front);
  }
  return shade/9.;
}
float planeShadow(vec3 p){'''),
 ('return (1.-smoothstep(1.8,6.+dy*.08,length(q)))*.46','return castShadow(p)*.61+(1.-smoothstep(1.8,6.+dy*.08,length(q)))*.15'),
 ('vec3(.376,.57,.737)','vec3(.346,.539,.727)'),
 ('.57*pow5(max(0.,dot(d,uSun)))','.42*pow5(max(0.,dot(d,uSun)))'),
 ('(.16*pow(a,14.)+.23*pow(a,72.)+.51*pow(a,650.))','(.105*pow(a,14.)+.19*pow(a,72.)+.44*pow(a,650.))'))
change('model.js',
 ('float spec=pow(H','float lit=1.-castShadow(vP+N*.022);\n  float spec=pow(H'),
 ('colour=albedo*(ambient*occ+uWarm*(nl*.79+.047))','colour=albedo*(ambient*occ*(.81+.19*lit)+uWarm*(lit*nl*.53+.028))'),
 ('colour+=uWarm*nl*.074+uWarm*spec*(.6+.4*metal);','colour+=lit*uWarm*(nl*.06+spec*(.47+.53*metal));'),
 ('colour+=uWarm*(spec*.61+pow(sat(dot(R,L)),42.));','''colour+=lit*uWarm*(spec*.61+pow(sat(dot(R,L)),42.));
    colour+=vec3(.38,.22,.085)*pow(1.-abs(R.y),7.);
    colour+=vec3(.21,.25,.285)*noise(R.xy*.57)*smoothstep(.05,.22,R.y);
    colour*=.94+.06*smoothstep(-.12,.39,R.y);'''),
 ('gl_FragColor=vec4(colour,1.);','''// Gentle highlight rolloff preserves the white lacquer in midday sun.
  if(vC.a<3.5){
    colour+=vec3(.128,.083,.043)*pow(1.-nv,2.)*lit;
    colour=min(colour,vec3(.795)+.225*(1.-exp(-max(vec3(0.),colour-.795)*4.44)));
  }
  gl_FragColor=vec4(colour,1.);'''),
 ('pose(f,preview)','pose(f,preview,blend=1)'),
 ('obj.rotateZ(f.route===1?.31:-.33)','obj.rotateZ((f.route===1?.31:-.33)*blend)'),
 ('obj.rotateX(.122)','obj.rotateX(.122*blend)'))
change('world.js',
 ('float relief=(.5-n)', '''vec2 faceUV=vec2(p.x-p.z*.69,p.y+p.z*.28);
  vec4 face=texture2D(uNoise,faceUV*.005);
  float jagged=(face.g-.5)*.54+(face.b-.5)*.32;
  float relief=jagged*.57+(.5-n)'''),
 ('stone+=.078*','stone+=.185*jagged+.078*'),
 ('(m-.5)*780.','(m-.5)*810.+jagged*489.'),
 ('float meadow=smoothstep(.46,.87','float meadow=smoothstep(.39,.82'),
 ('vec2 d=texture2D(uVapour,vUv).rg;', '''vec2 duv=vUv*vec2(1.,2.);
  vec3 churn=texture2D(uNoise,duv*.97+uTime*.00055).rgb;
  vec2 lookup=vUv+(churn.rg-.5)*vec2(.021,.014);
  lookup.y=clamp(lookup.y,floor(vUv.y*2.)*.5+.003,floor(vUv.y*2.)*.5+.497);
  vec2 d=texture2D(uVapour,lookup).rg;
  d.r+=(churn.r-.46)*.29+(churn.b-.5)*.055;
  d.g=smoothstep(.01,1.,d.g+(churn.g-.53)*.21)*.97;'''),
 ('col+=uRadiance*sun*(.14+pow(1.-d.g,.5)*.8);','col+=uRadiance*sun*(.097+pow(1.-d.g,.5)*.59);'),
 ('float alpha=d.g*smoothstep','float alpha=d.g*mix(.66,1.,smoothstep(900.,2380.,vP.y))*smoothstep'),
 ('for(let i=0;i<220;i++)','for(let i=0;i<182;i++)'),
 ('w=2300+rand()*4900','w=1750+rand()*4740'),
 ('w=850+rand()*2350','w=990+rand()*2080'),
 ('w*(.16+rand()*.17)','w*(.112+rand()*.23)'),
 ('x:-2020,y:1160,z:740,n:1,w:3220,h:630','x:-2020,y:1170,z:740,n:1,w:3320,h:438'),
 ('x:-850,y:540,z:-2100,n:0,w:1870,h:344','x:-1660,y:450,z:-3530,n:0,w:2150,h:279'))
change('main.js',
 ("import {Cockpit}", "import {AircraftShadow} from './shadow.js'\nimport {Cockpit}"),
 ('const scenery=new','const shadow=new AircraftShadow(plane,light)\nconst scenery=new'),
 ('let cockpit,menu','let intro=0,previewAngle=0,previewEl=0\nlet cockpit,menu'),
 ('menu=hangar;cam=0','''intro=!hangar&&menu&&!matchMedia('(prefers-reduced-motion: reduce)').matches?1:0
  previewAngle=routes[route].angle+orbit.angle;previewEl=orbit.elevation
  menu=hangar;cam=0'''),
 ('cam=(cam+1)%3','intro=0;cam=(cam+1)%3'),
 ('1,.77,1','1,.86,1'),('[0,.77,1]','[0,.86,1]'),
 ('const elv=t+orbit.elevation','const elv=t+orbit.elevation'),
 ('23.35*orbit.distance/Math.max(zooming,portrait?.5:.46)','23.6*orbit.distance/(portrait?Math.min(ar*.86,.73):zooming)'),
 ('focus.y+=portrait?-d*.084:-d*.014','focus.y+=portrait?-d*.084:-d*.026'),
 ('camera.fov=cam===2?45:57','''const ease=intro*intro*(3-2*intro)
    camera.fov=cam===2?45:57-14*ease'''),
 ('+(cam===2?.93:0)','+(cam===2?.93:0)+previewAngle*ease'),
 ('(cam===2?.215:.247)-f.pitch*.72+orbit.elevation','(cam===2?.215:.269)-f.pitch*.72+orbit.elevation+ease*(t+previewEl-.269)'),
 ('const d=(cam===2?24:41)*orbit.distance/Math.max(zooming,.482)','const d=((cam===2?24:38)*orbit.distance/Math.max(zooming,.482))*(1-ease)+ease*23.6/(portrait?Math.min(ar*.86,.73):Math.min(ar/1.6,1.14))'),
 ('focus.y+=cam===2?0:d*.086','focus.y+=cam===2?0:d*(.088*(1-ease)-ease*(portrait?.084:.026))'),
 ('plane.pose(f,menu)','plane.pose(f,menu||intro>0,menu?1:intro*intro*(3-2*intro))'),
 ('skyTime+=delta','skyTime+=delta;intro=Math.max(0,intro-delta/1.33)'),
 ('  renderer.render(scene,camera)','  shadow.update(renderer,scene,plane.root.visible&&!world.low)\n  renderer.render(scene,camera)'),
 ('let last=0','let last=0'))
change('cockpit.js',
 ('box(.81*side,-.358,-.837,.64,.22,.32','box(.935*side,-.386,-1.035,.48,.22,.24'),
 ('box(.78*side,-.251,-.874,.6,.019,.34','box(.91*side,-.297,-1.032,.5,.019,.23'),
 ('box(.50*side,-.34,-.88,.46,.22,.34','box(.514*side,-.36,-1.12,.51,.22,.24'),
 ('(.60+j*.046),-.22+j*.011,-.81','(.715+j*.046),-.249+j*.011,-.92'),
 ('box(0,-.343,-1.01,1.54,.09,.316','box(0,-.343,-1.12,1.54,.09,.26'),
 ('box(0,-.258,-1.025,.735,.18,.25','box(0,-.213,-1.075,.715,.113,.21'),
 ('box(0,-.192,-1.024,.77,.059,.286','box(0,-.157,-1.034,.77,.049,.292'),
 ('-.216,-.875','-.204,-.918'),('-.216,-.859','-.204,-.902'),
 ('const x=k*.457, y=k===0?-.393:-.435,z=-.912','const x=k*.45, y=k===0?-.376:-.409,z=-1.033'),
 ('c.rotate(f.bank)','c.rotate(-f.bank)'),('h.rotate(f.bank)','h.rotate(-f.bank)'),
 ('this.camera.aspect=aspect;', '''this.camera.fov=aspect<1?62:64
    this.camera.aspect=aspect;'''))
change('style.css',
 ('font:500 14px/1.45 inherit;','font-weight:500;line-height:1.45;'),
 ('#inFlight b{display:none}\n  #stick','#inFlight b{display:none}\n  #stick'),
 ('#alerts{top:22%}','#alerts{top:22%}#toast{bottom:34%}'),
 ('#toast{position:fixed;bottom:18%;','#toast{position:fixed;bottom:16%;'))
