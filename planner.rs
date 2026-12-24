const N:usize=257;
fn inside(p:&[f32],x:f32,z:f32)->bool {
 let mut ok=false;
 for i in (0..p.len()).step_by(2){
 let j=(i+2)%p.len();
 if (p[i+1]>z)!=(p[j+1]>z)&& x<(p[j]-p[i])*(z-p[i+1])/(p[j+1]-p[i+1])+p[i]{ok=!ok}
 }ok
}
#[no_mangle]
pub unsafe extern "C" fn survey(out:*mut f32,x:f32,z:f32){
 for (i,h) in std::slice::from_raw_parts_mut(out,N*N).iter_mut().enumerate(){
 *h=sky_world::relief::surface((x+(i%N)as f32*8.-1024.)as f64,(z+(i/N)as f32*8.-1024.)as f64)as f32;
 }
}
fn plan(h:&mut [f32],p:&[f32],sites:&mut [f32],pitch:usize)->usize{
 if p.len()<6{return 0}
 let mut mask=vec![false;N*N];
 for (i,v) in mask.iter_mut().enumerate(){
 *v=h[i]>3.&&inside(p,(i%N)as f32*8.-1024.,(i/N)as f32*8.-1024.);
 }
 let mut tmp=h.to_vec();
 for _ in 0..10{
 for i in N..N*N-N{
 if mask[i]&&i%N>0&&i%N<N-1{
 let mut v=0.;
 for j in [i-1,i+1,i-N,i+N]{v+=if mask[j]{h[j]}else{h[i]}}
 tmp[i]=h[i]*0.5+v*0.125;
 }}
 h.copy_from_slice(&tmp)
 }
 let mut k=0;
 for z in (5..N-5).step_by(pitch){
 for x in (5..N-5).step_by(pitch){
 let i=z*N+x;
 if k+3>sites.len()||h[i]<6. {continue}
 let mut slope=0f32;
 for a in z-2..=z+2{for b in x-2..=x+2{let j=a*N+b;
 slope=slope.max(if mask[j]{(h[j]-h[i]).abs()}else{99.});}}
 if slope>6.{continue}
 for a in z-1..=z+1{for b in x-1..=x+1{h[a*N+b]=h[i];}}
 sites[k..k+3].copy_from_slice(&[x as f32*8.-1024.,h[i],z as f32*8.-1024.]);k+=3;
 }} k/3
}
#[no_mangle]
pub unsafe extern "C" fn district(h:*mut f32,p:*const f32,n:usize,out:*mut f32,pitch:usize)->usize{
 plan(std::slice::from_raw_parts_mut(h,N*N),std::slice::from_raw_parts(p,n),std::slice::from_raw_parts_mut(out,12288),pitch.clamp(5,15))
}
#[test]fn perimeter(){
 let mut h=vec![10.;N*N];for i in 0..N*N{if i%N<128{h[i]=-3.}}
 let old=h.clone();let p=[-400.,-400.,400.,-400.,400.,400.,-400.,400.];let mut sites=vec![0.;12288];
 let n=plan(&mut h,&p,&mut sites,6);assert!(n>30);
 for s in sites[..3*n].chunks(3){assert!(s[0]>0.&&inside(&p,s[0],s[2]))}
 for i in 0..N*N{if old[i]<0.||!inside(&p,(i%N)as f32*8.-1024.,(i/N)as f32*8.-1024.){assert_eq!(h[i],old[i])}}
}
