    let theta=atan2(yy,p.x+.00001);
    let lobe=.41*cos(theta*3.+pulse.w+t*3.)+.23*sin(theta*7.-t*3.2);
    let sweep2=sq(abs(cos(theta)));
