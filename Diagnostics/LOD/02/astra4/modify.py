p='scan.rs'
s=open(p).read().replace('let mut frac','let mut changes=BTreeMap::new();let mut frac').replace('for i in 0..na{','''
let mat=|j:usize|{let idx=u(&b,if j<nf{a-4*nf+4*j}else{a+16*(j-nf)});f(&v,20+idx as usize*44+36)};
if id==0 { for j in 0..nt{let x=44+76*nc+16*j;let src=u(&b,x+12);let dst=u(&b,x+12+16*nt);
if src==u32::MAX||dst==u32::MAX||src==dst{continue}
let k=mat(src as usize);let l=mat(dst as usize);
if k.round()==l.round() && k!=l && (k.fract()==0.25||l.fract()==0.25){*changes.entry((k.to_string(),l.to_string())).or_insert(0)+=1;}
}}
for i in 0..na{''').replace('println!("{clusters}', 'println!("{changes:?}");println!("{clusters}')
open('change.rs','w').write(s)
p='src/simplify.rs'
s=open(p).read().replace('self.dark[t as usize] = area;', '''self.dark[t as usize] = area;
let w=self.wall[t as usize];
let sum:f64=(0..self.dark.len()).filter(|&j|self.alive[j]&&self.wall[j]==w).map(|j|self.dark[j]).sum();
let got=self.lost[w as usize];
assert!((got-sum).abs()<1e-9);
if got<0. {eprintln!("negative {got:e}");}''')
open(p,'w').write(s)
