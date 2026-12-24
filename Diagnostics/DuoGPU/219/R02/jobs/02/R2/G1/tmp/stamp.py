from pathlib import Path
p=Path('gp219.rs')
s=p.read_text().replace('        let meta = json!({','''        let lab: Value = serde_json::from_str(&lab218::meta_json()).map_err(io::Error::other)?;
        let meta = json!({
            "lab": lab,''')
p.write_text(s)
p=Path('decode.py')
s=p.read_text()
start=s.index('def hash_for(')
end=s.index('def parse_header(',start)
s=s[:start]+'''# Local trust anchors. A copied or renamed earlier capture cannot redefine its own variant.
PINNED = {
    'D': ('fingerprints.json','e9d4165b6320356d30efe215fdbfb40b08f71500f79e54c7b6540242ad56c479'),
    'G': ('g3.json','e90770eedd818dbdb56a882682eab0769c216c924624c4828237d4ffafa41884'),
    'GI': ('gi.json','67406e9268279472ba5ea6cf12cab04763502311b99ccee8fc6ed6b19a28bab0'),
}
LIBS=('apple','hardware','daylight','clear_dusk','nocturnal','night')
RASTER='37769e22b637b0afe00be6566babfbceb13417b427143fa99725c21021a989dd'
POST='799513c3f15bac4a84bc4945ab5ab2f2aa2b573e6ee055007841c4dfada2e1e9'


@lru_cache(maxsize=3)
def manifest(variant):
    name,expected=PINNED[variant]
    raw=Path(__file__).with_name(name).read_bytes()
    check(hashlib.sha256(raw).hexdigest()==expected,'library manifest drift')
    return json.loads(raw)


def hash_for(plane, lib, variant='G'):
    if plane=='D':
        return manifest('D')[str(lib)]['on']
    return manifest(variant)[plane][str(lib)]


def seal(lab):
    # Match C03's build and in-process selection record, including unloaded entries.
    fields=[lab['requested'],lab['actual']]
    for name in LIBS:
        fields.extend(lab['libs'][name][k] for k in ('origin','sha256','note'))
    fields.append(lab['resources'])
    result=0xcbf29ce484222325
    for f in fields:
        for b in f.encode()+b'\\xff':
            result=((result^b)*0x100000001b3)&0xffffffffffffffff
    return f'{result:016x}'


def verify_lab(receipt,meta,lib,town):
    lab=receipt['lab']
    check(lab['actual']==lab['requested']=='GP' and lab['partial']==''
          and lab['resources']==meta['resources'] and lab['post']==POST and
          set(lab['libs'])==set(LIBS) and lab['seal']==receipt['seal']==seal(lab),
          'wrong C03 source seal or incomplete laboratory metadata')
    for pos,name in enumerate(LIBS):
        src=lab['libs'][name]
        check(src['id']==pos and type(src['loaded']) is bool and src['note']=='','bad library or fallback')
        if src['loaded']:
            sha=hash_for(meta['plane'],pos,meta['variant']) if pos else RASTER
            check(src['origin']==('GP' if pos else 'A') and src['sha256']==sha,'mixed GP libraries')
        else:
            check(pos not in (0,1,lib,town) and src['origin']=='-' and src['sha256']=='','missing GP source')


'''+s[end:]
s=s.replace("    selection=state['selection']","    verify_lab(receipt,meta,lib,town)\n    selection=state['selection']")
s=s.replace("              and app['lab']['resources'] == meta['resources']", "              and app['lab']['libs']==receipt['lab']['libs'] and app['lab']['resources'] == meta['resources']")
s=s.replace("    hashes = json.loads(Path(__file__).with_name('fingerprints.json').read_text())", "    hashes = manifest('D')")
p.write_text(s)
p=Path('verify.py')
s=p.read_text()
start=s.index("    app=dict(build='220'")
end=s.index('    texts={entry',start)
s=s[:start]+'''    lab=dict(actual='GP',requested='GP',partial='',resources=resources,post=decode.POST,
             libs={name:dict(id=i,origin='GP' if i else 'A',loaded=True,note='',
                  sha256=decode.hash_for(plane,i,variant) if i else decode.RASTER)
                   for i,name in enumerate(decode.LIBS)})
    lab['seal']=receipt['seal']=decode.seal(lab)
    receipt['lab']=lab
    app=dict(build='220',gpu='fixture',os='fixture',model='fixture',run=run,mode='nora-photos',quality=quality,
             period=period,lab=lab)
''' +s[end:]
s=s.replace("        for obj,k,v in ((receipt['inputs']['mirror'],'generation',2),","""        for obj,k,v in ((receipt['lab']['libs']['night'],'sha256','a'*64),
                         (receipt['inputs']['mirror'],'generation',2),""")
s=s.replace('    seen=set()\n    for plane,i,sha,value',"""    seen=set()
    sys.path.insert(0,str(D/'jobs/MSL/R2/M1'))
    import msl219
    groups,bases={},{}
    for plane,i,sha,value""")
s=s.replace("        full=tools['diagnostic'](", """        bases[patch.LIBS[i-1]]=raw
        groups.setdefault(plane,{})[patch.LIBS[i-1]]=value
        full=tools['diagnostic'](""")
s=s.replace("    require(len(seen)==20,'incomplete GI matrix')","""    require(len(seen)==20,'incomplete GI matrix')
    for key,group in groups.items():
        notes=msl219.check_texts(bases,group)
        fails=[item for item in notes if item['level']=='FAIL']
        require(not fails,repr(fails[:4]))
        print('M1 GI',key,'FAIL=0 WARN',dict(Counter(item['cat'] for item in notes if item['level']=='WARN')))""")
s=s.replace("    for key in ('pipeline.rs','gp219.rs'):", """    for key in ('pipeline.rs','gp219.rs'):
        subprocess.run([os.environ.get('FMT','rustfmt'),'--edition','2021','--config',
                        'skip_children=true','--emit','stdout'],input=gi[key].encode(),
                       stdout=subprocess.DEVNULL, check=True)""")
p.write_text(s)
