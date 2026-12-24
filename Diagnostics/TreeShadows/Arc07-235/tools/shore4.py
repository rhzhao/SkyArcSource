from patchlib import change
f='shaders/common.wgsl'
change(f,' let y=mix(mix(h.x,h.y,f.x),mix(h.z,h.w,f.x),f.y);\n let plane_weight=smoothstep(1.5,5.,p.y)', ''' // Use the same edge profile on either side of each surveyed lake.
 // Match lake footprints as well as heights so an unrelated hillside
 // crossing the same contour keeps its continuous slope filter.
 var bank=p.y;
 if abs(p.y-738.)<5. && all(abs(p.xz-vec2f(-6800.,4340.))<vec2f(3150.,2110.)){
    bank=abs(p.y-738.);
 }else if abs(p.y-1264.)<5. && all(abs(p.xz-vec2f(8920.,-7930.))<vec2f(2230.,2940.)){
    bank=abs(p.y-1264.);
 }else if abs(p.y-20.2)<5.7 && all(abs(p.xz-vec2f(2392.,-2968.))<vec2f(2360.,2600.)){
    bank=min(abs(p.y-19.6),abs(p.y-20.8));
 }
 let y=mix(mix(h.x,h.y,f.x),mix(h.z,h.w,f.x),f.y);
 let plane_weight=smoothstep(1.5,5.,bank)''')
