from pathlib import Path
p=Path('gp219.rs');s=p.read_text()
s=s.replace('    mirrors: Cell<u8>,','''    mirrors: Cell<u8>,
    producers: std::cell::RefCell<Vec<Value>>,
    draws: std::cell::RefCell<Vec<Value>>,''')
s=s.replace('            mirrors: Cell::new(0),','''            mirrors: Cell::new(0),
            producers: Default::default(),
            draws: Default::default(),''')
s=s.replace('        self.mirrors.set(0);','''        self.mirrors.set(0);
        self.producers.borrow_mut().clear();
        self.draws.borrow_mut().clear();''')
s=s.replace('    pub(super) fn mirror_reader', '''    pub(super) fn producer(&self, slot: u64, u: &super::frame::Uniforms, inputs: Option<Value>) {
        let words: &[u32] = bytemuck::cast_slice(std::slice::from_ref(u));
        self.producers.borrow_mut().push(json!({"slot":slot,"globals":words,"static":inputs}));
    }

    pub(super) fn fine(&self, pages: Value, grid_bytes: u64) {
        self.draws.borrow_mut().push(json!({"fine":pages,"water":[],"grid_bytes":grid_bytes}));
    }

    pub(super) fn sea(&self, r: &std::ops::Range<u32>) {
        let mut draws=self.draws.borrow_mut();
        let Some(rows)=draws.last_mut().and_then(|d|d["water"].as_array_mut()) else {
            self.command.set(0);
            return;
        };
        rows.push(json!([r.start,r.end]));
    }

    pub(super) fn mirror_reader''')
s=s.replace('        stamp["sources"]["bindings"]=json!({','''        let producers=self.producers.take();
        let slots=self.writers.borrow().iter().map(|&(s,_)|s)
            .filter(|s|matches!(*s,6|9|10)).collect::<Vec<_>>();
        if producers.len()!=slots.len() || producers.iter().zip(slots).any(|(p,s)|
            p["slot"]!=s || p["globals"]!=main["globals"] || p["static"]!=main["static"]) {return;}
        let draws=self.draws.take();
        if draws.len()!=2 || draws[0]!=draws[1] {return;}
        stamp["sources"]["bindings"]=json!({
            "producers":producers,"draws":draws,''')
p.write_text(s)
p=Path('patch.py');s=p.read_text()
i=s.index("    files['trial.rs'] = cold_route")
s=s[:i]+'''    # The original main and its replay are now both present. Observe actual
    # submitted pages and draw ranges without advancing either iterator.
    scene=files['scene.rs']
    for slot,after in ((10,'let [x, y, w, h] = layer_crop(bounds, t.size);'),
                       (6,'triangle(e, &pipes.cloud, 3);'),(9,'e.set_render_pipeline_state(&pipes.foliage);')):
        pos=scene.index(after)
        source='self.inputs.bind(e);'
        at=scene.rindex(source,0,pos)
        if scene[at+len(source):pos].strip():
            raise ValueError('GP producer input changed')
        scene=scene[:at]+"""if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {
                    gp.producer("""+str(slot)+""",&u,self.inputs.gp219_bind(e,true));
                } else { self.inputs.bind(e); }"""+scene[at+len(source):]
    for anchor,body in (('for (_, m) in &fine {', """if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {
            gp.fine(serde_json::json!(fine.iter().map(|(tile,m)|
                (tile.id,m.gp219_input,m.gp219_packed,m.cut)).collect::<Vec<_>>()), self.grid.length());
        }
        for (_, m) in &fine {"""),
                        ('for i in sea {', """for i in sea {
            if let Some(gp)=t.gp219.as_ref().filter(|gp|gp.requested.get()) {gp.sea(&i);}""")):
        if scene.count(anchor)!=2:
            raise ValueError('GP draw anchor drift '+anchor)
        scene=scene.replace(anchor,body)
    files['scene.rs']=scene
''' +s[i:]
p.write_text(s)
p=Path('gc3_sources.py');s=p.read_text()+'''    written={v[0] for v in att if v[4]}
    expected=[dict(slot=i,globals=g,static=tex) for i in (10,6,9) if i in written]
    check(bindings['producers']==expected,'cloud, condensation or foliage binding mismatch')
    a,b=bindings['draws']
    check(a==b and a['grid_bytes']==4*src['water'][1],'visible pages, water grid or replay ranges')
    pages,uploads=dict(state['active']),dict(packed['active'])
    check(len({r[0] for r in a['fine']})==len(a['fine']) and
          all(k in pages and pages[k]==r and uploads[k]==v and uint(last) and last*v[4]<=v[2]
              for k,r,v,last in a['fine']),'foreign fine page')
    stop=0
    for lo,hi in a['water']:
        check(uint(lo) and uint(hi) and stop<=lo<hi<=src['water'][1] and lo%3==hi%3==0,
              'invalid water range')
        stop=hi
'''
p.write_text(s)
p=Path('verify.py');s=p.read_text().replace("    packed=dict(city=[page]", """    events['producers']=[dict(slot=x,globals=stamp['globals'],static=tex) for x in ([6,9] if direct else [6])]
    draw=dict(fine=[[0,[4,5,6],page,6]],water=[[0,6]],grid_bytes=24)
    events['draws']=[draw,copy.deepcopy(draw)]
    packed=dict(city=[page]""")
s=s.replace("(event,'mirror_readers',1),","(event,'mirror_readers',1),(event,'producers',[]),(event['draws'][1],'water',[]),")
p.write_text(s)
