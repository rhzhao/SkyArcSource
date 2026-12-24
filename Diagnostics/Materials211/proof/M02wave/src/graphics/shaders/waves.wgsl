// Shared with the offline GPU probe. Eight 0.7.4 carriers and the coordinate Jacobian.
// M02: each carrier's deep-water frequency sqrt(9.81*|k|) depends only on its
// fixed wave vector, so callers pass it as a constant instead of evaluating two
// vector square roots per call. Values are the FP32 results of the same formula.
fn carrier(p:vec2f,t:f32,amplitude:vec4f,kx:vec4f,kz:vec4f,omega:vec4f,phase:vec4f)->vec3f{
 let theta=kx*p.x+kz*p.y-omega*t+phase;
 let s=sin(theta);let d=amplitude*cos(theta)*(1.+.44*s);
 return vec3f(dot(amplitude,s+.22*(s*s-.5)),dot(d,kx),dot(d,kz));
}
fn swell(xz:vec2f,t:f32)->vec3f{
 let u=dot(xz,vec2f(.009,-.018))+.114*t;
 let v=dot(xz,vec2f(.029,.013))-.193*t;
 let su=sin(u);let cu=cos(u);let sv=sin(v);let cv=cos(v);
 let p=xz+vec2f(7.2*su+2.3*cv,4.8*sv-5.3*cu);
 let h=carrier(p,t,vec4f(.382,.222,.153,.091),vec4f(.070,.098,.137,.178),vec4f(.032,.027,-.024,.115),vec4f(.868937016,.998598993,1.16809106,1.44184256),vec4f(0.,1.36,3.41,5.235))+
       carrier(p,t,vec4f(.041,.037,.026,.018),vec4f(-.066,.240,.169,.045),vec4f(.132,.042,-.133,.203),vec4f(1.20323086,1.54602063,1.45248771,1.42820609),vec4f(4.68,1.1,2.65,3.92));
 let a=7.2*h.y*cu+5.3*h.z*su;
 let b=4.8*h.z*cv-2.3*h.y*sv;
 return vec3f(h.x,h.y+.009*a+.029*b,h.z-.018*a+.013*b)*(2.49/1.11);
}
