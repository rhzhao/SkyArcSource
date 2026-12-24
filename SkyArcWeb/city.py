def change(file,*changes):
  path='src/'+file
  s=open(path).read()
  for a,b in changes:
    if a not in s: print('missing',file,a)
    s=s.replace(a,b)
  open(path,'w').write(s)
change('main.js',
   ('import {AircraftShadow}', 'import {AircraftShadow,CityShadow}'),
   ('const orbit=', 'const cityShadow=new CityShadow(scenery,light)\nconst orbit='),
   ('  shadow.update(renderer','  if(scenery.city.visible)cityShadow.update(renderer,scene)\n  shadow.update(renderer'))
change('lighting.js',('this.u={uShadowOn','this.u={uCityDepth:{value:null},uCityMatrix:{value:new T.Matrix4()},uShadowOn'),
   ('uniform sampler2D uOcclusion;', '''uniform sampler2D uCityDepth;
uniform mat4 uCityMatrix;
float cityShade(vec3 p){
  if(any(greaterThan(abs(p.xz-vec2(2530.,-3000.)),vec2(1960.,2860.))))return 0.;
  vec3 l=(uCityMatrix*vec4(p,1.)).xyz*.5+.5;
  if(any(greaterThan(abs(l-.5),vec3(.497))))return 0.;
  float s=0.;
  for(int j=-1;j<=1;j++)for(int i=-1;i<=1;i++){
    float front=texture2D(uCityDepth,l.xy+vec2(float(i),float(j))*.00055).r;
    s+=smoothstep(.00081,.0017,l.z-front);
  }
  return s/9.;
}
uniform sampler2D uOcclusion;'''))
change('world.js',
 ('col*=1.-planeShadow(p);\n  col*=1.-.14','col*=1.-planeShadow(p)-cityShade(p)*.42;\n  col*=1.-.14'),
 ('float s=shade(p);','float s=shade(p);'),
 ('float alpine=smoothstep(550.,1180.,p.y+n*280.);','float alpine=smoothstep(550.,1180.,p.y+n*280.);'),
 ('float cold=smoothstep(.82,1.,uWarm.b);', 'float cold=smoothstep(.82,1.,uWarm.b);'),
 ('vec3 base=mix(stone,green,meadow);','''vec3 base=mix(stone,green,meadow);
  vec3 scarp=texture2D(uNoise,faceUV*vec2(.0013,.003)+n*.021).rgb;
  base*=1.+(.24*scarp.g+.174*face.g-.201)*(1.-meadow);
  base*=.93+.15*grain.b;'''))
change('model.js',
   ('(.81+.19*lit)','(.93+.07*lit)'),
   ('vec3(.805,.843,.85)','vec3(.851,.886,.89)'),
   ('colour+=vec3(.128,.083,.043)*pow(1.-nv,2.)*lit;', '''colour+=vec3(.154,.108,.062)*pow(1.-nv,2.)*(.34+.66*lit);
    colour+=vec3(.093,.047,.016)*exp(-abs(R.y)*9.4)*(.45+max(0.,dot(R,L)));'''))
change('scenery.js',
 ('const surface=', 'const surface='),
 ('float gloss=smoothstep(.03,.18,fract(facade.x))*smoothstep(.06,.21,fract(facade.y));','''float gloss=smoothstep(.03,.18,fract(facade.x))*smoothstep(.06,.21,fract(facade.y));
   gloss=mix(gloss,.64,smoothstep(900.,3600.,distance(p,cameraPosition)));'''),
 ('vec3 pane=.19*c+.54*atmosphere(dir);','''vec3 pane=.18*c+.57*mix(vec3(.13,.24,.35),atmosphere(dir),smoothstep(-.48,.35,dir.y));
   pane*=.81+.19*smoothstep(.04,.36,fract(facade.y*.25));
   pane+=.19*pow(max(0.,dot(dir,uSun)),40.);'''),
 ('c*=1.-planeShadow(p);','''if(p.z<0.){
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
 c*=1.-planeShadow(p);'''),
 ('const palette=[blue,','const urban=[],street=random(336)\n    const palette=[blue,'),
 ('[.69,.702,.72],[.31,.36,.41],light','[.54,.52,.45],[.31,.36,.41],[.68,.731,.776]'),
 ('add(x,h+.32,z,130,.35,126,[.41,.48,.45])','''const park=street()>.91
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
        }'''),
 ('const alt=34+264','const alt=27+285'),
 ('w=29+r()*20,d=24+r()*22','w=27+r()*26,d=24+r()*26'),
 ('add(px,h+y+.8,pz,w+1,1.6,d+1,light)','''add(px,h+y+.8,pz,w+1,1.6,d+1,street()>.41?concrete:light)
          if(street()>.35)add(px+w*.16,h+y+2.9,pz-d*.18,7.7,3.8,8.9,blue)
          if(y>120&&street()>.38){
            add(px,h+y+10,pz,w*.78,23,d*.78,blue)
            add(px,h+y+23,pz,w*.84,2,d*.84,concrete)
            this.blocks.at(-1)[4]+=24
          }
          if(y>80){
            for(let level=30;level<y-2;level+=39)add(px,h+level,pz,w+.91,1.3,d+.91,concrete)
          }'''),
 ('const list=[],cx=ix', 'const list=ix===1&&iz===-2?urban:[],cx=ix'),
 ('g.boundingSphere=new T.Sphere(new T.Vector3(cx,400,cz),1410)','g.boundingSphere=new T.Sphere(new T.Vector3(cx,400,cz),list===urban?2800:1410)'),
 ('const pine=new T.ConeGeometry(.23,1.2,5,1,true).translate(0,.40,0)','''const pine=new T.ConeGeometry(.23,1.2,6,3,true).translate(0,.40,0)
    const needles=pine.getAttribute('position')
    for(let i=0;i<needles.count;i++){
      const factor=1.02+.26*Math.sin(i*70.33)
      needles.setXYZ(i,needles.getX(i)*factor,needles.getY(i)+.064*Math.cos(i*8),needles.getZ(i)*factor)
    }
    pine.computeVertexNormals()'''),
 ('vC*=.68+position.y*.46;','vC*=.51+position.y*.79;'))
change('physics.js',('angle:-.62','angle:-.43'))
