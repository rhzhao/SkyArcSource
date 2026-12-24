s=open('change.rs').read().replace('let mut changes','let mut bad=0;let mut max=0f32;let mut dark=0;let mut changes').replace('if id==0 { for j','{ for j').replace('let k=mat(src as usize);', '''let pos=|x:usize,h:usize|{let i=u(&b,x);f(&b,go+24*ng+12*(if i>=1<<31{(i-(1<<31)) as usize}else{ns+i as usize})+4*h)};
for c in 0..3 {let mut d=0.;let mut e=0.;for h in 0..3{let z=pos(x+16*nt+c*4,h)-pos(x+c*4,h);d+=z*z;let y=half(z);let r=if y&32767==0{0.}else{f32::from_bits((((y&32767) as u32)<<13)+(112<<23))};e+=(z.abs()-r).powi(2);}if e.sqrt()>d.sqrt()/2048.{bad+=1;max=max.max(e.sqrt());}}
let k=mat(src as usize);''').replace('if k.round()==l.round()', '''if l==37.||l==37.25||l==59.{let i=dst as usize;let red=if i<nf{f(&v,20+44*u(&b,a-4*nf+4*i) as usize+24)}else{f(&b,a+16*(i-nf)+4)};
if red<=0.103 && (red.sqrt()*64.).round()>=21.{dark+=1;}}
if k.round()==l.round()''').replace('println!("{changes:?}', 'println!("bad={bad} max={max} dark={dark} {changes:?}')
open('audit.rs','w').write(s)
