//! Re-evaluate the exact shell corner test used in 222; compare visible terrain.
fn main() {
    let s = [0x44e3_c982,0x41f0_f379,0xc524_9a39,0x4087_faa3,0x40fa_8635,0x40fa_327b,0x3d3e_1345,0xbf7f_b966].map(f32::from_bits);
    println!("site,sample,x,z,survey_ground,visible_surface,water,passes_survey,passes_visible,water_above_visible_m");
    for (site,dx,dz) in [("old",0.,0.),("near",60.,25.),("far",400.,-300.)] {
        let (a,b)=(s[6],s[7]);
        let c=[s[0]+dx,s[2]+dz];
        for (id,(u,v)) in [(1.,1.),(1.,-1.),(-1.,1.),(-1.,-1.),(0.,0.)].into_iter().enumerate(){
            let (lx,lz)=(u*s[3],v*s[5]);
            let (x,z)=((c[0]+lx*a+lz*b) as f64,(c[1]+lx*b-lz*a) as f64);
            let g=sky_world::ground(x,z);
            let y=sky_world::relief::surface(x,z);
            let w=sky_world::water(x,z);
            assert!(g.is_finite()&&y.is_finite()&&w.is_finite());
            println!("{},{},{:.6},{:.6},{:.6},{:.6},{:.6},{},{},{:.6}",site,id,x,z,g,y,w,g>w+0.5,y>w+0.5,w-y);
        }
    }
}
