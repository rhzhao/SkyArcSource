from patchlib import change,Path
import os,sys
D=Path(__file__).resolve().parents[1]
os.chdir(D/sys.argv[1]/'graphics')
change('src/apple/tree_run.rs','    pub(crate) fn rgba(&self)', '''    pub(crate) fn refresh(&mut self) {
        self.scene.as_mut().unwrap().invalidate_shadows();
    }
    pub(crate) fn rgba(&self)''')
change('src/apple/tree_review.rs','    save(&root.join(f[1]),&data);','''    save(&root.join(f[1]),&data);
    if stage=="repeated" {
       b.refresh();
       render(&mut b,session,cam,true);
       let forced=b.rgba();
       let count=data.chunks_exact(4).zip(forced.chunks_exact(4)).filter(|(x,y)|x!=y).count();
       let max=data.iter().zip(&forced).map(|(a,b)|a.abs_diff(*b)).max().unwrap();
       eprintln!("cache comparison {} {count} {max}",f[3]);
    }''')
change('src/apple/tree_review.rs',' let mut b=Backend::new(SIZE,period_id);',''' let mut b=Backend::new(SIZE,period_id);
 if stage=="repeated" {
  use crate::world::lighting::{heights,horizon,Bake};
  let heights = heights();
  let pack=horizon::build(heights,Bake::Sun(period_id==0));
  if period_id==0 {fs::write(root.join("height.bin"),bytemuck::cast_slice(heights)).unwrap();}
  fs::write(root.join("horizon.bin"),bytemuck::cast_slice(&pack)).unwrap();
 }''')
