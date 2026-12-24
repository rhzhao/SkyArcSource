s=open("src/simplify.rs").read().replace("let list = std::mem::take(&mut self.fan[a as usize]);", """let mut audit=vec![];
        let list = std::mem::take(&mut self.fan[a as usize]);""").replace("if depth > SHALLOW ||", """if depth > SHALLOW {audit.push((t,depth));}
            if depth > SHALLOW ||""").replace('self.fan[b as usize] = fan;', '''self.fan[b as usize] = fan;
        for &(t,d) in &audit{if !self.alive[t as usize]{continue}
        let w=self.wall[t as usize];let n=audit.iter().filter(|&&(i,_)| self.alive[i as usize]&&self.wall[i as usize]==w).count();
        let due=sunk(d,self.lost[w as usize])*self.o.retreat;
        if n>1 && due>cost.max(self.moved)+1e-6{eprintln!("gap {n} {d} {} {due} {cost} {}",self.lost[w as usize],self.moved);}
        }''')
open('src/simplify.rs','w').write(s)
