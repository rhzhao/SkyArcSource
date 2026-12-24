print(d.name)
func hash(_ a:[Float])->Int{ var h=Hasher(); a.withUnsafeBytes{h.combine(bytes:$0)}; return h.finalize() }
func rep(_ l:String,_ m:Mesh,_ o:Opt,_ n:Int=300){ let g=GMesh(m); var im=[Int:([Float],Int)](); 
 for _ in 0..<n{ let a=run(g,o); let h=hash(a); if let x=im[h]{im[h]=(x.0,x.1+1)}else{im[h]=(a,1)} }
 let s=im.values.sorted{$0.1>$1.1}; let base=s[0].0; let ds=s.dropFirst().map{ diff(base,$0.0,0).count }
 var big=0; for x in s.dropFirst(){ big=max(big,diff(base,x.0,0.1).count) }
 print("\(l): \(n) redraws, distinct images \(s.count), most common \(s[0].1), px differing from it max \(ds.max() ?? 0) (normal off by >0.1: \(big))") }
for N in [20,60,150,300]{ let f=fold(N)
 rep("N=\(N) plain        ",f,Opt()); rep("N=\(N) plain+depth  ",f,Opt(depth:true)); rep("N=\(N) never write  ",f,Opt(side:1)); rep("N=\(N) indep verts  ",explode(f),Opt()); rep("N=\(N) coplanar     ",fold(N,0),Opt()); rep("N=\(N) flat normal  ",explode(f),Opt(flat:1)) }
