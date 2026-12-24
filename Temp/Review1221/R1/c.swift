print(d.name)
// Where do pixels change after one cut? Test the "batches of B consecutive triangles" rule for all B.
func quadIds(_ id:[Float],_ i:Int)->[Int]{ let x=(i%S)&(~1), y=(i/S)&(~1); return [y*S+x,y*S+x+1,(y+1)*S+x,(y+1)*S+x+1].map{Int(id[$0*4])-1}.filter{$0>=0} }
for N in [60,150,300]{ let m=fold(N), g=GMesh(m), T=m.idx.count/3, id=run(g,Opt(id:true)), a=run(g,Opt()), w=run(g,Opt(side:1))
 // unmerged spots along the draw: a pair (t,t+1) sharing an edge whose cross-pixels are never wrong
 for cut in [T/2+101,T/2+50,T/3]{ let c=run(g,Opt(cuts:[cut])); let ch=diff(a,c)
  let before=ch.filter{ quadIds(id,$0).max()! < cut }.count
  let span=ch.map{ quadIds(id,$0).min()! - cut }
  var best:[(Int,Int,Int)]=[]
  for B in stride(from:8,through:512,by:1){ // explained: some pair in the quad changes batch relation
   var ex=0, all=0
   for i in ch{ let q=Array(Set(quadIds(id,i))); var hit=false
    for u in 0..<q.count{ for v in 0..<u{ let s=q[u],t=q[v]; let r0 = s/B==t/B; let f={(k:Int)->Int in k<cut ? k/B : 1_000_000+(k-cut)/B}; if r0 != (f(s)==f(t)) {hit=true} } }; if hit{ex+=1} }
   _=all; all=1; best.append((ex,B,0)) }
  best.sort{ $0.0>$1.0 }
  print("N=\(N) T=\(T) cut \(cut): changed \(ch.count), all before cut \(before), min-tri offset range \(span.min() ?? 0)...\(span.max() ?? 0); plain wrong \(wrong(g,a,id).0); best B:", best.prefix(5).map{"\($0.1):\($0.0)"}.joined(separator:" "), " B=248:", best.first{$0.1==248}!.0)
 } ; _=w }
