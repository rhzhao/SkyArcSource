from pathlib import Path
p=Path('patch.py')
s=p.read_text().replace('        self.gp219_installed=self.gp219_static().map(|objects|Box::new(serde_json::json!({','''        let Ok(lab)=serde_json::from_str::<serde_json::Value>(&super::lab218::meta_json()) else {return;};
        self.gp219_installed=self.gp219_static().map(|objects|Box::new(serde_json::json!({
            "content":lab["content"],"resources":lab["resources"],''')
p.write_text(s)
p=Path('gp219.rs')
s=p.read_text().replace('        let meta = json!({','''        let installed = &stamp["sources"]["installed"];
        if installed["content"] != lab["content"] || installed["resources"] != lab["resources"]
            || (!lab["seal_version"].is_null() &&
                (lab["seal_version"] != 2 || lab["content"].as_str().map(str::len) != Some(16))) {
            return Err(io::Error::other("GP219 scene digest drift"));
        }
        let meta = json!({''')
p.write_text(s)
p=Path('decode.py')
s=p.read_text().replace("    fields.append(lab['resources'])","""    fields.append(lab['resources'])
    if 'seal_version' in lab or 'content' in lab:
        check(lab.get('seal_version')==2 and re.fullmatch('[0-9a-f]{16}',lab.get('content','')),
              'missing C03 v2 scene content')
        fields.append(lab['content'])""")
s=s.replace("    selection=state['selection']","""    installed=state['sources']['installed']
    check(installed['resources']==meta['resources'] and installed['content']==receipt['lab'].get('content'),
          'wrong scene content at handoff')
    selection=state['selection']""")
s=s.replace("and app['rows']==690 and app['interrupted']", "and app['rows']==690 and app['end_low_power']==0 and app['interrupted']")
s=s.replace("        args=launch.get('args',[])","""        check(not launch.get('recovery',False) and launch['mode']==('nora-photos' if meta['nora'] else 'photos')
              and launch.get('weather',0)==0 and launch.get('model','Arc07')=='Arc07'
              and launch.get('plane') in (None,meta['plane'])
              and launch.get('plane_sha') in (None,meta['library_sha256'])
              and launch.get('resources') in (None,meta['resources'])
              and launch.get('library_sha256') in (None,meta['library_sha256'])
              and (not meta['nora'] or str(launch['build'])==str(app['build'])), 'wrong launch or host evidence')
        args=launch.get('args',[])""")
s=s.replace("    return dict(meta, quality=q,", """    return dict(meta, content=receipt['lab'].get('content'), quality=q,""")
p.write_text(s)
p=Path('verify.py')
s=p.read_text().replace("installed=dict(site='Renderer.pending.try_recv',serial=2,objects=copy.deepcopy(obj))","installed=dict(site='Renderer.pending.try_recv',serial=2,objects=copy.deepcopy(obj),\n                                        content='e'*16,resources='abcdef0123456789')")
s=s.replace("lab=dict(actual='GP'","lab=dict(seal_version=2,content='e'*16,actual='GP'").replace("rows=690,interrupted=False","rows=690,end_low_power=0,interrupted=False")
s=s.replace("(installed,'serial',1),","(installed,'serial',1),(installed,'content','b'*16),\n                         (receipt['lab'],'content','d'*16),(receipt['lab'],'seal_version',1),")
p.write_text(s)
p=Path('pair.py')
s=p.read_text().replace("resources=m['resources'],library=m['library']","resources=m['resources'],content=m['content'],library=m['library']")
s=s.replace("keys=('runs','build','device','quality','resources','trace_generation'","keys=('runs','build','device','quality','resources','content','period','library','town','trace_generation'")
s=s.replace("    check(any(r['winners']", """    for key in ('library_sha256','town_sha256'):
        check(all([v[key] for v in r['planes']]==[v[key] for v in reports[0]['planes']]
                  for r in reports),'changed main or town library')
    check(any(r['winners']""")
p.write_text(s)
