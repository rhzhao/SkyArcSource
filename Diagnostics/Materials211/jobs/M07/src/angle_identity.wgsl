    // theta=atan2(yy,p.x+.00001) only enters through cos/sin of 1, 3, 6
    // and 7 theta. Take them from the unit vector by exact multiple-angle
    // identities; the time phases are folded once per ray.
    let w=vec2f(p.x+.00001,yy);
    let h2=dot(w,w);
    let cs=select(vec2f(1.,0.),w*inverseSqrt(h2),h2>0.);
    let cc=cs.x*cs.x;
    let c3=cs.x*(4.*cc-3.);let s3=cs.y*(4.*cc-1.);
    let c6=c3*c3-s3*s3;let s6=2.*s3*c3;
    let c7=c6*cs.x-s6*cs.y;let s7=s6*cs.x+c6*cs.y;
    let lobe=.41*(c3*f.c1-s3*f.s1)+.23*(s7*f.c2-c7*f.s2);
    let sweep2=cc;
