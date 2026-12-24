from pathlib import Path
p=Path('src/volume.js')
s=p.read_text().replace('  vec3 sun=normalize(uSun/vScale)*.061;', '''  vec3 sun=normalize(uSun/vScale)*.061;
  vec2 uvw=(vP.xz+vec2(vP.y*.65,vP.y))*.00064;
  vec3 w=texture2D(uNoise,uvw+uTime*.00054).rgb-.5;
  p+=(w*.044+vec3(w.z,w.x,w.y)*.029);''')
s=s.replace('float a=1.-exp(-cell.x*stepLen*.0054);','float a=1.-exp(-cell.x*stepLen*(.0054+.001*w.x));')
s=s.replace('  update(clouds,low,on){','''  // Blend the nearby cloud into cockpit haze while the camera crosses
  // the box. Trilinear CPU sampling uses the same small density texture.
  haze(c,eye){
    const x=127*((eye.x-c.wx)/(c.n?-c.w:c.w)+.5)
    const y=63*((eye.y-c.y)/(c.h*1.38)+.5)
    const z=63*((eye.z-c.z)/(c.w*.61)+.5)
    if(x<0||x>=127||y<0||y>=63||z<0||z>=63)return 0
    const a=Math.floor(x),b=Math.floor(y),d=Math.floor(z)
    let value=0
    for(let k=0;k<2;k++)for(let j=0;j<2;j++)for(let i=0;i<2;i++){
      const w=(1-Math.abs(x-a-i))*(1-Math.abs(y-b-j))*(1-Math.abs(z-d-k))
      value+=w*bytes[2*(a+i+128*(b+j+64*(d+k)))]
    }
    return value/255
  }
  update(clouds,low,on){''')
p.write_text(s)
p=Path('src/lighting.js')
s=p.read_text().replace('this.u={uTrace:', 'this.u={uMist:{value:0},uTrace:').replace('uTime,uStrength,uAir,uClouds;','uTime,uStrength,uAir,uClouds,uMist;')
s=s.replace('vec3 air(vec3 col,vec3 p){', '''vec3 atmosphere(vec3 d);
vec3 cloudLight(vec3 d){
  return mix(vec3(.74,.807,.881),vec3(1.,.979,.934),.27+.56*pow5(max(0.,dot(d,uSun))));
}
vec3 air(vec3 col,vec3 p){''')
s=s.replace('  return mix(mix(col,haze,sat(fog)),horizon(d),smoothstep(11700.,16500.,dist));','''  col=mix(col,haze,sat(fog));
  if(dist>11500.)col=mix(col,atmosphere(d),smoothstep(11500.,16100.,dist));
  if(uMist>.001)col=mix(col,cloudLight(d),uMist*(1.-exp(-dist*.0025)));
  return col;''')
s=s.replace('  return c;\n}\nuniform sampler2D uTerrain;', '  return mix(c,cloudLight(d),uMist);\n}\nuniform sampler2D uTerrain;')
p.write_text(s)
p=Path('src/world.js')
s=p.read_text().replace('    this.volume.obj.visible=on','    this.volume.obj.visible=on\n    this.light.u.uMist.value=0')
s=s.replace('      c.d=(eye.x-c.wx)**2+(eye.y-c.y)**2+(eye.z-c.z)**2','''      c.d=(eye.x-c.wx)**2+(eye.y-c.y)**2+(eye.z-c.z)**2
      if(c.d<c.w*c.w)this.light.u.uMist.value=Math.max(this.light.u.uMist.value,this.volume.haze(c,eye)*.978*this.light.u.uClouds.value)''')
s=s.replace('    this.cloudData.sort((p,q)=>q.d-p.d)','''    this.cloudData.sort((p,q)=>q.d-p.d)
    // The settled, distant layer is sorted separately from the near volumes.''')
s=s.replace('float alpha=d.g*smoothstep','float alpha=(1.-uMist)*d.g*smoothstep')
s=s.replace('  vec3 col=base*diffuse;', '''  vec3 col=base*diffuse;
  if(dist<4200.){
    vec2 detailUV=vec2(p.x+.41*p.z,p.y+.59*p.z)*vec2(.038,.083);
    vec4 detail=texture2D(uNoise,detailUV+.139*face.rg);
    float gravel=.41*(detail.r-.52)+.33*(detail.g-.45)+.096*(grain.a-.5);
    float boundary=smoothstep(.57,.79,detail.g+.24*strata.b-.064);
    col*=1.+(gravel-.27*boundary)*(.95-.62*snow)*(1.-smoothstep(1750.,4200.,dist));
  }''')
s=s.replace('  if(dist<10500.&&ray.y>.001){','  if(uTrace>.5&&dist<10500.&&ray.y>.001){')
s=s.replace('    reflection=mix(traced,reflection,smoothstep(6500.,10500.,dist));','    reflection=mix(reflection,traced,smoothstep(.001,.035,ray.y)*(1.-smoothstep(6500.,10500.,dist)));')
p.write_text(s)
p=Path('src/physics.js')
s=p.read_text().replace('    this.sas=true;','    this.leftLift=this.rightLift=this.dragForce=0\n    this.sas=true;')
s=s.replace('    for(const {r,n,area,span,vertical} of panels){', '''    this.leftLift=this.rightLift=this.dragForce=0
    for(const {r,n,area,span,vertical} of panels){''')
s=s.replace('      this.pushAt(element,r)', '''      if(r.x<0)this.leftLift+=element.y
      else this.rightLift+=element.y
      this.dragForce+=element.z
      this.pushAt(element,r)''')
p.write_text(s)
p=Path('src/model.js')
s=p.read_text().replace('        arrow.setLength(.45+Math.min(6,Math.abs(f.load)*2.73),.59,.32)\n        arrow.rotation.z=f.load<0?Math.PI:0','''        const force=i?f.rightLift:f.leftLift
        arrow.setLength(.35+Math.min(6,Math.abs(force)*.000072),.55,.25)
        arrow.rotation.z=force<0?Math.PI:0''').replace('this.drag.setLength(.6+Math.min(7,f.speed*f.speed*.00012*(1+f.gear+3*f.airbrake)),.65,.34)','this.drag.setLength(.35+Math.min(7,Math.abs(f.dragForce)*.00015),.65,.34)')
p.write_text(s)
p=Path('src/cockpit.js')
s=p.read_text().replace('    this.map=compassMap()', '''    // The lower console enters the field of view in portrait and wide touch
    // layouts. The real 3D levers use the same input state as the flight model.
    const handle=this.handle=new T.Group(),lever=this.lever=new T.Group()
    lower.add(handle,lever)
    handle.position.set(.265,-.968,-.873)
    lever.position.set(-.266,-.963,-.878)
    const item=(parent,x,y,z,w,h,d,i,r=.006)=>parent.add(box(x,y,z,w,h,d,i,r))
    item(handle,0,.076,0,.033,.165,.036,2)
    item(handle,0,.175,0,.069,.179,.061,0,.018)
    item(handle,-.008,.264,0,.116,.073,.069,1,.014)
    item(handle,.014,.273,.042,.028,.023,.014,4)
    item(handle,-.038,.253,.042,.021,.013,.012,2)
    for(let i=0;i<4;i++)item(handle,0,.133+i*.021,.032,.056,.009,.007,2,.003)
    for(const s of [-1,1]){
      item(lever,s*.03,.09,0,.024,.19,.029,2)
      item(lever,s*.035,.194,0,.067,.079,.114,1,.017)
      item(lever,s*.035,.194,.057,.058,.012,.005,4,.002)
    }
    batch(handle,mats,finish);batch(lever,mats,finish)
    this.map=compassMap()''')
s=s.replace('    this.lower.visible=scale<1','''    this.lower.visible=scale<1
    this.handle.rotation.set(f.stickPitch*.26,0,-f.stickRoll*.26)
    this.lever.rotation.x=.45-.93*f.throttle''')
p.write_text(s)
