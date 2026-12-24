print(d.name)
func rep(_ label:String,_ m:Mesh,_ o0:Opt=Opt(),_ cut:Int=101){
 let g=GMesh(m), T=m.idx.count/3
 var oi=o0; oi.id=true; oi.side=0; let id=run(g,oi)
 var o=o0; let a=run(g,o); o.cuts=[T/2+cut]; let c=run(g,o)
 var p=o0; p.side=1; let w=run(g,p); p.cuts=[T/2+cut]; let wc=run(g,p)
 let e:Float = o0.enc==1 ? 0.5/255 : 1e-3
 let ws = o0.enc==0 ? "wrong plain \(wrong(g,a,id).0) write \(wrong(g,w,id).0) /\(wrong(g,a,id).1)" : "bgra8 srgb"
 print("  \(label): \(ws); plain vs write \(diff(a,w,e).count); cut plain \(diff(a,c,e).count) cut write \(diff(w,wc,e).count)") }
for N in [20,60,150]{ let f=fold(N)
 print("N=\(N) tris \(f.idx.count/3)")
 rep("shared row order      ",f)
 rep("one attachment + depth",f,Opt(depth:true))
 rep("two attachments       ",f,Opt(att:1))
 rep("bgra8 srgb + depth    ",f,Opt(enc:1,depth:true))
 rep("vertex order rotated 1",rot(f,1)); rep("vertex order rotated 2",rot(f,2))
 rep("triangles reversed    ",rev(f)); rep("triangles shuffled    ",shuffle(f))
 rep("independent vertices  ",explode(f)); rep("independent + shuffled",shuffle(explode(f)))
 rep("coplanar              ",fold(N,0))
}
// true per-face normal carried flat: does the write change anything else, incl. depth ties?
for N in [20,60,150]{ let e=explode(fold(N))
 rep("FLAT normal N=\(N)      ",e,Opt(flat:1,depth:true))
 var two=e; let sh=shuffle(e); two.idx=e.idx+sh.idx
 // second copy has different flat colours, same positions -> depth ties decided by order
 let g1=two; let off=UInt32(e.vs.count/3); var tw2=Mesh(vs:e.vs+e.vs,nn:e.nn+e.nn.map{-$0},idx:e.idx+sh.idx.map{$0+off}); _=g1; _=tw2.idx.count
 let g=GMesh(tw2); let T=tw2.idx.count/3
 let a=run(g,Opt(flat:1,depth:true)), w=run(g,Opt(side:1,flat:1,depth:true)), c=run(g,Opt(flat:1,depth:true,cuts:[T/3+5]))
 print("  FLAT ties N=\(N): plain vs write \(diff(a,w).count), cut \(diff(a,c).count)"); tw2.idx=[] }
