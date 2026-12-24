from pathlib import Path
p=Path('patch.py')
s=p.read_text()
s=s.replace("    if g3:\n        files['gp219.rs'] = one(files['gp219.rs'], 'const EXTRA: &[Plane] = &[];', extra_planes())", """    if g3 is not False:
        variant = 'G' if g3 is True else g3
        if variant not in ('G','GI'):
            raise ValueError('GP219 choose an independent G or GI bundle')
        files['gp219.rs'] = one(files['gp219.rs'], 'const EXTRA: &[Plane] = &[];', extra_planes(variant))
        files['gp219.rs'] = one(files['gp219.rs'], 'const VARIANT: &str = "D";', f'const VARIANT: &str = "{variant}";')""")
s=s.replace('def pair_sources():',"""DIAGNOSTICS = {
    'G': ('g3','e90770eedd818dbdb56a882682eab0769c216c924624c4828237d4ffafa41884',
          '74bb4ac8f22aaf0d2b9e5746013106057e87f86a4787bdcb16b0fdf559880e1d'),
    'GI': ('gi','67406e9268279472ba5ea6cf12cab04763502311b99ccee8fc6ed6b19a28bab0',
           'f0472bd6157693b39eb949937644ddc38b2815c0392da0ef6d6a64806af1647e'),
}


def pair_sources(variant='G'):""")
s=s.replace("""    hashes = json.loads((here/'g3.json').read_text())
    delta = json.loads((here/'g3_deltas.json').read_text())""","""    name, h1, h2 = DIAGNOSTICS[variant]
    def pinned(suffix, digest):
        data = (here/(name+suffix)).read_bytes()
        if sha256(data).hexdigest() != digest:
            raise ValueError('GP219 diagnostic adapter changed: '+name)
        return json.loads(data)
    hashes, delta = pinned('.json',h1), pinned('_deltas.json',h2)""")
s=s.replace('def extra_planes():',"def extra_planes(variant='G'):")
s=s.replace('in pair_sources())','in pair_sources(variant))')
p.write_text(s)
p=Path('gp219.rs')
s=p.read_text().replace('const EXTRA: &[Plane] = &[];', '''const EXTRA: &[Plane] = &[];
const VARIANT: &str = "D";''')
s=s.replace('"schema": "GP219-R2",','''"schema": "GP219-R2", "variant": if SELECTED.get().is_some() { VARIANT } else { "D" },''')
p.write_text(s)
p=Path('decode.py')
s=p.read_text()
s=s.replace("def hash_for(plane, lib):", "def hash_for(plane, lib, variant='G'):")
s=s.replace("return json.loads(Path(__file__).with_name('g3.json').read_text())[plane][str(lib)]","""name={'G':'g3.json','GI':'gi.json'}[variant]
    return json.loads(Path(__file__).with_name(name).read_text())[plane][str(lib)]""")
s=s.replace("def parse_header(line, plane='D'):","def parse_header(line, plane='D', variant='G'):")
s=s.replace("sha==hash_for(plane,lib)", "sha==hash_for(plane,lib,variant)")
s=s.replace('    return dict(run=run, plane=plane, serial=int(serial)',"""    return dict(run=run, plane=plane, variant='D' if plane=='D' else variant, serial=int(serial)""")
s=s.replace("('run','plane','resources','library_sha256','serial','shot')","('run','plane','variant','resources','library_sha256','serial','shot')")
s=s.replace("hash_for(meta['plane'],town)","hash_for(meta['plane'],town,meta['variant'])")
s=s.replace('except (OSError, ValueError, KeyError','except (OSError, ValueError, TypeError, KeyError')
p.write_text(s)
p=Path('pair.py')
s=p.read_text()
s=s.replace('def compare(paths):',"def compare(paths,variant='G'):")
s=s.replace('decode.parse_header(f.readline(512),plane)','decode.parse_header(f.readline(512),plane,variant)')
s=s.replace("report={'shot':paths[0].stem,", "report={'variant':variant,'shot':paths[0].stem,")
s=s.replace("    args=parser.parse_args()", "    parser.add_argument('--variant',choices=('G','GI'),default='G')\n    args=parser.parse_args()")
s=s.replace('reports=[compare(paths) for paths in zip(*sets)]','reports=[compare(paths,args.variant) for paths in zip(*sets)]')
p.write_text(s)
p=Path('verify.py')
s=p.read_text().replace("receipt=dict(schema='GP219-R2',run=run", "receipt=dict(schema='GP219-R2',variant=m['variant'],run=run")
s=s.replace("        return {**files,**hooks}","        hooks['pipeline.rs']=v3['pipeline'](files['pipeline.rs'])\n        return {**files,**hooks}")
s=s.replace("    require(pair['gp219.rs'].count(", """    gi=third(patch.host_sources(f,g3='GI'))
    require(gi['gp219.rs'].count('struct G3Observation {')==21,'20 GI sources')
    require('const VARIANT: &str = "GI";' in gi['gp219.rs'] and
            'const VARIANT: &str = "G";' in pair['gp219.rs'],'variant selection')
    rejects(patch.host_sources,f,'unknown')
    require(pair['gp219.rs'].count(""")
s=s.replace("        rejects(pair.compare,files[::-1])","        rejects(pair.compare,files[::-1])\n        rejects(pair.compare,files,'GI')")
s=s.replace('independent G3 A/G × ID/material','independent G3 A/G and A/GI × ID/material')
p.write_text(s)
