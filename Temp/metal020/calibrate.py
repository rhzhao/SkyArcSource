from pathlib import Path
p=Path('graphics/src/apple/ui.rs')
s=p.read_text().replace('if y1 - y0 > 8.0 {','if r.cy() >= view.y + 7.0 && r.cy() <= view.bottom() - 7.0 {').replace('if !seated && !(s.debug && lay.compact) {','if !seated && !((s.debug || s.flyout != 0) && lay.compact) {')
p.write_text(s)
p=Path('graphics/shaders/common.wgsl')
s=p.read_text().replace('var c=mix(horizon()*.80,zenith,1.-exp(-y*5.4));','''var c=mix(vec3f(.180,.170,.222),zenith,1.-exp(-y*4.3));''').replace('vec3f(.050,.062,.143),vec3f(.025,.040,.109)','vec3f(.065,.095,.183),vec3f(.036,.061,.156)').replace('vec3f(.058,.020,.068)','vec3f(.039,.027,.050)').replace('smoothstep(top-.014,top+.014,y)','smoothstep(top-.028,top+.025,y)').replace('vec3f(.050,.060,.106),shadow*reach*.82','vec3f(.055,.134,.215),shadow*reach*.94').replace('vec3f(.130,.060,.084)','vec3f(.125,.047,.062)').replace('vec3f(.091,.090,.174)+vec3f(.235,.101,.044)','vec3f(.081,.110,.176)+vec3f(.235,.101,.044)')
s=s.replace('fn skyBase(rd:vec3f)', '''// At altitude the horizon is beyond the finite square wave grid. Both
// the last ocean patches and the part below the horizon in sky_fs use
// this continuation. Do not extend terrain, RT, or the wave mesh.
fn twilight_distance(rd:vec3f,eye:vec3f)->vec3f{
 let dep=sqrt(2.*max(eye.y,0.)/EARTH_RADIUS);
 let sea=smoothstep(dep-.005,dep+.005,-rd.y);
 let haze=mix(twilight_sky(rd),marine_scatter(rd)*.82,sea);
 return twilight_clouds(haze,eye,rd,1e9);
}
fn skyBase(rd:vec3f)''')
s=s.replace('return twilight_clouds(twilight_sky(rd),world,rd,1e9);','''if world.y>0. && rd.y<0. {return twilight_distance(rd,world);}
    return twilight_clouds(twilight_sky(rd),world,rd,1e9);''')
s=s.replace('let sea=smoothstep(dep-.005,dep+.005,-rd.y);','let sea=smoothstep(max(0.,dep-.005),dep+.005,-rd.y);')
p.write_text(s)
p=Path('graphics/shaders/scene.wgsl')
s=p.read_text().replace('let value=tonemap(fog(c,s.p)).rgb;', '''var value=tonemap(fog(c,s.p)).rgb;
 let off=length(ray.xz);
 if afterglow() && off>23500. {
    let rd=-v;
    if g.atmosphere.x<=0. && g.climate.x==0. {
       let eye=g.origin.xyz+g.eye.xyz;
       let veil=(1.-smoothstep(.0,.046,abs(rd.y)))*exp(-max(0.,eye.y)*.00144);
       let far=mix(twilight_distance(rd,eye),marine_scatter(rd),.24*veil);
       value=mix(value,tonemap(far).rgb,smoothstep(23500.,34500.,off));
    }
 }''')
assert s.count('let off=length(ray.xz)')==1
p.write_text(s)
