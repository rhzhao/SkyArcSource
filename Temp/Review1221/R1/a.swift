print(d.name)
let names=[0:"none",1:"never atomic add",2:"never plain write",3:"never texture write",4:"never buffer READ",5:"never discard",6:"early_fragment_tests",7:"early+never atomic",8:"sample_mask out",9:"never simd_sum",10:"barycentric",11:"never ray query",12:"always atomic",13:"depth(any) out",14:"never fb fetch",15:"ray query always",16:"quad_sum"]
for (label,m) in [("fold60 shared",fold(60)),("fold150 shared",fold(150))]{
 let g=GMesh(m), T=m.idx.count/3, id=run(g,Opt(id:true))
 print("== \(label) tris \(T)")
 for s in 0...16{ let a=run(g,Opt(side:s,depth:s==13)), c=run(g,Opt(side:s,depth:s==13,cuts:[T/2+101])), w=wrong(g,a,id)
  print(String(format:"  side %2d %-24@ wrong %6d (%.1f%%)  one cut changes %5d",s,names[s]! as NSString,w.0,100*Double(w.0)/Double(w.1),diff(a,c).count)) } }
