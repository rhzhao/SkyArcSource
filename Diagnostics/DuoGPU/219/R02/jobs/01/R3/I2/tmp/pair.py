from pathlib import Path
p=Path('map_cut219.rs')
s=p.read_text().replace('        camera: u8,','        camera: u8,\n        vp: [f32;16],').replace('            camera: v.camera,','            camera: v.camera,\n            vp:v.vp.to_cols_array(),')
s=s.replace('        Request {','''        Discard {tile:usize,reason:&'static str,charged_bytes:u64},
        Request {''')
s=s.replace('            || !matches!(arg("--period"), Some("0" | "1"))','            || !matches!(arg("--period").unwrap_or("0"),"0"|"1")')
s=s.replace('            || !matches!(arg("--quality"), Some("1" | "2"))','            || !matches!(arg("--quality").unwrap_or("1"),"1"|"2")')
a=s.index('            || ![\n',s.index('if count("--map")'))
b=s.index('            || arg("--diag219")',a)
s=s[:a]+'''            || !["--run","--diag219","--map-cut219"].iter().all(|k|count(k)==1)
            || !["--period","--quality"].iter().all(|k|count(k)==0 || (count(k)==1 && arg(k).is_some()))
'''+s[b:]
p.write_text(s)
p=Path('map_cpu.py')
s=p.read_text().replace('        struct View{pose:Sample,','''        struct Matrix;
        impl Matrix{fn to_cols_array(&self)->[f32;16]{[1.;16]}}
        struct View{vp:Matrix,pose:Sample,''').replace('let mut v=View{pose:', 'let mut v=View{vp:super::Matrix,pose:')
p.write_text(s)
p=Path('map_patch.py')
s=p.read_text().replace('  (\'        match Geometry::upload(d, m) {\',','''  ("""            if keep[id] {
                self.upload(d, id, m);""","""            if !keep[id] && map_cut219::begin().is_some() {
                map_cut219::event(map_cut219::Event::Discard{tile:id,reason:"outside_plan",charged_bytes:cost(&m)});
            }
            if keep[id] {
                self.upload(d, id, m);"""),
  ("""            || self.bytes + size > self.limit
        {
            return;""","""            || self.bytes + size > self.limit
        {
            if map_cut219::begin().is_some() {
                let reason=if size==0 {"empty"} else if self.active.contains_key(&id) {"resident"}
                    else if self.active.len()>=SLOTS {"slots"} else {"budget"};
                map_cut219::event(map_cut219::Event::Discard{tile:id,reason,charged_bytes:size});
            }
            return;"""),
  ('        match Geometry::upload(d, m) {',''')
p.write_text(s)
p=Path('duo-map-cut.py')
s=p.read_text().replace("STREAM={'stream','request','expand','upload'}", "STREAM={'stream','request','expand','upload','discard'}")
s=s.replace("            if is_map:\n                require(all(maps[0][k]==row[k] for k in ('x','y','z'))", """            require(len(row['vp'])==16 and all(finite(v) for v in row['vp']),'Invalid view matrix')
            if is_map:
                require(all(maps[0][k]==row[k] for k in ('x','y','z','vp'))""")
s=s.replace("                if k!='request':","""                if k=='discard':
                    require(row['reason'] in ('outside_plan','empty','resident','slots','budget')
                            and row['charged_bytes']>=0,'Unknown tile disposition')
                if k in ('expand','upload'):""")
s=s.replace("    result=dict(run=meta['run'],build=meta['build']", """    pose={k:maps[0].get(k) for k in ('x','y','z','camera','vp')} if maps else None
    result=dict(run=meta['run'],build=meta['build']""")
s=s.replace("        entry=meta['entry'],stop=", """        map_pose=pose,notes_io=[(r.get('phase'),r.get('bytes')) for r in notes],
        skip_drawable=sum(r.get('reason')=='drawable' for r in rows('skip')),
        skip_in_flight=sum(r.get('reason')=='in_flight' for r in rows('skip')),
        discarded_tiles=sum(r['event']=='discard' and r['scope']=='map' for r in streams),
        entry=meta['entry'],stop=""")
s=s.replace("[(r.get('phase'),r.get('bytes')) for r in notes]","[[r.get('phase'),r.get('bytes')] for r in notes]")
s=s.replace("    if '\"event\":\"end\"' not in text:", """    if '"event":"end"' not in text and '"event":"invalid"' not in text:""")
s=s.replace("    if not events or events[-1]['event']!='end':\n        return None","""    if not events or events[-1]['event']!='end':
        return 'invalid' if any(e['event']=='invalid' for e in events) else None""")
s=s.replace('def main():','''def pair(flight,cold,**expected):
    require(flight!=cold,'Two different runs required')
    first=offline(flight,entry='flight',**expected)
    other=offline(cold,entry='cold',**expected)
    require(first['status']!='incomplete' and other['status']!='incomplete'
            and first['run']!=other['run'],'Invalid or reused control')
    require(all(first[k]==other[k] for k in ('build','period','quality','map_pose','notes_io')),
            'Different build, view, notes input size, period or quality')
    require((flight/'libraries.json').read_bytes()==(cold/'libraries.json').read_bytes(),
            'Different hardware, library or resource snapshot')
    return dict(status='paired',flight_eligible=False,full60=first['frames']==other['frames']==60,
                flight=first,cold=other)


def main():''')
s=s.replace("    parser.add_argument('--build',type=int)", """    parser.add_argument('--build',type=int)
    parser.add_argument('--control',type=Path,metavar='COLD_RUN')""")
s=s.replace('    if opts.offline:\n        result=offline(', """    if opts.control:
        if not opts.offline or opts.entry=='cold':
            parser.error('--control requires --offline FLIGHT_RUN')
        result=pair(opts.offline,opts.control,build=opts.build,period=opts.period,quality=opts.quality)
    elif opts.offline:
        result=offline(""")
p.write_text(s)
p=Path('map_test.py')
s=p.read_text().replace('out_h=y,camera=0,','out_h=y,camera=0,vp=[1.]*16,')
a=s.index('def assembly():')
s=s[:a]+'''def paired_control():
    with tempfile.TemporaryDirectory(dir=HERE/'tmp') as tmp:
        def make(entry,quality):
            meta,ev=fixture(3,q=quality,entry=entry)
            dest=Path(tmp)/(entry+str(quality))
            dest.mkdir()
            meta['run']='map-'+dest.name
            for row in ev:
                row['run']=meta['run']
            if entry=='cold':
                ev[2].update(phase='read',bytes=11)
                ev.insert(3,dict(ev[2],phase='decode'))
                for i,row in enumerate(ev):
                    row['seq']=i
                ev[-1]['reserved']=ev[-1]['seq']
            (dest/'run.json').write_text(json.dumps(meta))
            (dest/'launch.log').write_text(log(ev))
            MAP['write_results'](dest,*analyze(meta,ev))
            return dest
        flight=make('flight',1)
        cold=make('cold',1)
        wrong=make('cold',2)
        assert MAP['pair'](flight,cold)['full60'] is False
        for bad in (wrong,flight):
            try:
                MAP['pair'](flight,bad)
            except ValueError:
                pass
            else:
                raise AssertionError('Mismatched control accepted')
        print('Read-only pair verifies entry, quality, library snapshot and map view. Short runs remain short.')


'''+s[a:]
s=s.replace('    traces()\n    assembly()', '    traces()\n    paired_control()\n    assembly()')
p.write_text(s)
