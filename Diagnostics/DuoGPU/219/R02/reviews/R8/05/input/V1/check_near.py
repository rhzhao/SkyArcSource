"""Read the actual isolated C04 functions, not a newly written projection."""
from pathlib import Path
import subprocess
import sys
import tempfile

from check_cpu import HERE,RUST,part,D

OLD=D/'reviews/R6/05/input/C04/src'
NEW=D/'reviews/R7/05/input'/'C04/src'
TEST=r'''
#![allow(dead_code)]
mod c04mirror219 {
    pub(crate) type Box3=[f32;6];
    const WORLD:f32=32768.;
    // ORIGINAL_GATES
}
mod old;
mod new;
fn main() {
    let mut vp=[0f32;16];
    vp[0]=1.; vp[5]=1.; vp[11]=-1.; vp[14]=0.55;
    let o=[0.;4];
    for (name,z,valid) in [("cross",-0.4,false),("touch",-0.55,false),
         ("band",-0.60,false),("band-upper",-0.675,false),("far",-0.9,true)] {
        let b=[-0.1,-0.1,-1.,0.1,0.1,z];
        let corners=old::project_corners(&vp,&o,&b).unwrap();
        let w=corners[7].h[3]-corners[7].err[3];
        let near=corners[7].h[2]+corners[7].err[2];
        assert!(w>0.);
        assert_eq!(w>near,valid);
        assert_eq!(new::project_corners(&vp,&o,&b).is_some(),valid);
        println!("{name}: Wlo={w:.8} Zhi={near:.8} R6=some R7_project={valid}");
    }
    assert!(new::project_corners(&vp,&o,&[0.,0.,-1.,1.,1.,f32::NAN]).is_none());
    let d=new::Diag{u:[-0.5,0.5],v:[-0.5,0.5]};
    assert!(old::cells_separated(&old::Diag{u:d.u,v:d.v},&[],8));
    assert!(!new::cells_separated(&d,&[],8));
    let c=|x| new::Cell{x0:x,x1:x,y0:0.,y1:0.};
    assert!(!new::cells_separated(&d,&[c(0.5)],8));
    assert!(!new::cells_separated(&d,&[c(f64::from_bits(0.5f64.to_bits()+1))],8));
    assert!(!new::cells_separated(&d,&[c(0.8),c(0.5)],8));
    assert!(!new::cells_separated(&d,&[c(0.8)],0));
    assert!(new::cells_separated(&d,&[c(0.8)],1));
    println!("R6 empty list vacuous. R7 empty, tangent, 1 ulp, mixed, over-budget keep. Separated control ok.");
}
'''

def main():
    assert (OLD/'c04mirror219.rs').read_bytes()==(NEW/'c04mirror219.rs').read_bytes()==(HERE/'mirror/c04mirror219.rs').read_bytes()
    gates=part((NEW/'c04mirror219.rs').read_text(),'pub(crate) fn valid_view(','/// Conservative outside test')
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as work:
        root=Path(work)
        for peer,key in [(OLD,'old'),(NEW,'new')]:
            code=(peer/'c04oblique219.rs').read_text()
            if peer==NEW:
                for mark in ['down(c.x0 + c.y0)','up(c.x1 + c.y1)','down(c.x0 - c.y1)','up(c.x1 - c.y0)']:
                    assert mark in code
            (root/(key+'.rs')).write_text(code)
        (root/'main.rs').write_text(TEST.replace('// ORIGINAL_GATES',gates))
        subprocess.run([RUST/'rustc','--edition=2021','main.rs','-o','near'],cwd=root,check=True)
        subprocess.run([root/'near'],cwd=root,check=True)
    print('C04 CPU-only companion. Neither oblique model is a V1 submission decision.')


if __name__=='__main__':
    if not __debug__ or not sys.dont_write_bytecode: raise SystemExit('python3 -B check_near.py')
    main()
