p='sky-lod/src/simplify.rs'
s=open(p).read().replace('        w.collapse(s.a, s.b, now);','''        let k=w.slot[w.part[s.a as usize] as usize] as usize;
        let spent=w.spent[s.a as usize];
        let pred=w.fading(s.a,s.b,0.);
        let full=w.cost(s.a,s.b,true).unwrap();
        assert!(w.cost(s.a,s.b,false).unwrap()<=full);
        let mut exact=full;
        if w.vanishes(s.a,s.b)&&!w.hosted(s.a,s.b,full.max(0.02)*2.) {exact*=w.o.bare;}
        assert_eq!(exact,now);
        w.collapse(s.a, s.b, now);
        if let Some(q)=w.small.get(k) {
          let share=(1.-Work::total(&q.now)/q.open).clamp(0.,1.);
          let post=q.whole*share*((share-0.25)*4.).clamp(0.,1.)*w.o.outline;
          if post>pred+1e-6 && spent+post>now+1e-6 {eprintln!("under {} {} {} {} {} {} {} {}",s.a,s.b,pred,post,spent,now,error,q.list.len());}
        }''')
open(p,'w').write(s)
