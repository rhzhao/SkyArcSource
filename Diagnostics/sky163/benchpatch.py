from pathlib import Path
p=Path('flightref/graphics/src/atlas.rs')
s=p.read_text()
ref=s[s.index('fn atlas_review()'):s.index('// GPU-free checks')]
ref=ref[:ref.index('        let mut enc =')] + '''        let mut file=std::fs::OpenOptions::new().create(true).append(true).open("/tmp/sky163/time-159.csv").unwrap();
        use std::io::Write;
        for repeat in 0..=120 {
        let now=std::time::Instant::now();
''' +ref[ref.index('        let mut enc ='):ref.index('        enc.copy_texture_to_buffer(')]+'''        gpu.queue.submit(Some(enc.finish()));
        gpu.device.poll(w::Maintain::Wait);
        let ms=now.elapsed().as_secs_f64()*1000.;
        if repeat>0 {writeln!(file,"{:02},{repeat},{ms:.4}",v[0] as u32).unwrap();}
        }
    }
}
'''
ref=ref[:ref.index('    let buf = gpu.device.create_buffer')] +ref[ref.index('    for line in'):]
p.write_text(s.split('// A1B 159')[0]+'// A1B 159\n#[test]\n#[ignore]\n'+ref.replace('atlas_review()', 'timed_159()'))
p=Path('a0/graphics/src/apple/render.rs')
s=p.read_text()
t=s[:s.index('        let td=TextureDescriptor::new();td.set_width(1024)')] +'''        cmd.commit();cmd.wait_until_completed();assert_eq!(cmd.status(),MTLCommandBufferStatus::Completed);
        true
    }
}
''' +s[s.index('#[test] fn reference162()'):]
t=t[:t.index(' std::env::set_var("FILE"')]+'''let n=period*8+a[0] as u8;
 if ![3,15,20,25].contains(&n){continue;}
 let mut file=std::fs::OpenOptions::new().create(true).append(true).open("/tmp/sky163/time-162.csv").unwrap();
 use std::io::Write;
 for repeat in 0..=120{
 let now=std::time::Instant::now();
 '''+t[t.index('objc::rc::autoreleasepool(||assert!(r.draw'):t.rindex(' }}')]+'''let ms=now.elapsed().as_secs_f64()*1000.;
 if repeat>0 {writeln!(file,"{n:02},{repeat},{ms:.4}").unwrap();}
 }
 }}
}
'''
p.with_name('render.sav').write_text(s)
p.write_text(t)
for i,period in zip([3,15,20,25],['day','dusk','sunset','night']):
 dest=Path('perf')/period
 dest.mkdir(parents=True,exist_ok=True)
 (dest/'views.txt').write_text((Path('dev')/period/'views.txt').read_text().splitlines()[(i-1)%8]+'\n')
