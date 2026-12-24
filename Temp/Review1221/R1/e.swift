print(d.name)
// footprint = length(fwidth(w)) as used by the game: does it still move once normals are fixed?
for N in [20,60,150]{ let g=GMesh(fold(N)), T=g.m.idx.count/3
 let a=run(g,Opt(flat:2)), c=run(g,Opt(flat:2,cuts:[T/2+101])), w=run(g,Opt(side:1,flat:2)), x=run(GMesh(explode(fold(N))),Opt(flat:2))
 func big(_ p:[Float],_ q:[Float],_ r:Float)->Int{ var n=0; for i in 0..<S*S where p[i*4]>0 && q[i*4]>0 { if abs(p[i*4]-q[i*4])/q[i*4]>r {n+=1} }; return n }
 print("N=\(N) footprint shared: vs never-write >1% \(big(a,w,0.01)) >10% \(big(a,w,0.1)); one cut >1% \(big(a,c,0.01)) >10% \(big(a,c,0.1)); independent vertices vs never-write >1% \(big(x,w,0.01))") }
// same positions, shared indices, but index order far apart vs near: distance needed to merge
let f=fold(60), T=f.idx.count/3
for k in [1,2,4,8,16,32,64,128]{ // interleave so that the two triangles of an edge are k apart
 var o=f; var p=[Int](); for b in 0..<k{ var t=b; while t<T { p.append(t); t+=k } }; o.idx=p.flatMap{ [f.idx[$0*3],f.idx[$0*3+1],f.idx[$0*3+2]] }
 let g=GMesh(o); print("  stride \(k): wrong \(wrong(g,run(g,Opt()),run(g,Opt(id:true))))") }
// repeat stability: 20 re-renders of the same content
do { let g=GMesh(fold(150)); let a=run(g,Opt()); var m=0; for _ in 0..<40{ m=max(m,diff(a,run(g,Opt()),0).count) }; print("40 repeats, max px different: \(m)") }
