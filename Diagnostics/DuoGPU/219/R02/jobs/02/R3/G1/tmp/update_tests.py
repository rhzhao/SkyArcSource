from pathlib import Path
p=Path('verify.py')
s=p.read_text()
s=s[:s.index('    pair=third(')]+'''    pair=third(patch.host_sources(f,g3=True,gc3=True))
    require(pair['gp219.rs'].count('struct G3Observation {')==21,'expected 20 GC3 shaders')
    require('const VARIANT: &str = "GC3";' in pair['gp219.rs'],'wrong variant')
    for a,bad in ((False,True),(True,False),(True,'GC3'),('GC3',True)):
        rejects(patch.host_sources,f,a,bad)
    rejects(patch.host_sources,dict(f,**{'trace.rs':f['trace.rs']+' g2_generation'}),True,True)
    require('g3_glass_ray(' not in pair['gp219.rs'],'earlier candidate in GC3')
    picker=pair['gp219.rs'].split('pub(super) fn pick(')[1].split('pub(super) fn crc')[0]
    require('lib_sha(' not in picker and 'item.0 == plane' in picker and
            'item.1 == lib as u8' in picker,'GP plane must survive a second Programs::new')
    require('gp219_install();' in b['render.rs'] and 'Renderer.pending.try_recv' in b['scene.rs']
            and 'gp219_binding' in b['trace.rs'] and 'gp219_catalog' in b['inputs.rs']
            and 'digest' in b['geometry.rs'] and 'shadow_binding.set' in b['scene.rs']
            and b['scene.rs'].count('gp.mirror_reader(')==2,'missing source tap')
    require('const VARIANT: &str = "D";' in b['gp219.rs'],'default not off')
'''+s[s.index("    require('super::gp219::pick"):]
s=s[:s.index("    print('independent G3 A/G")]+"""    print('GC3 four planes, D, G2 isolation, repeated selection and source anchors checked')
    for key in ('pipeline.rs','gp219.rs'):
"""+s[s.index("        subprocess.run([os.environ.get('FMT','rustfmt'),'--edition','2021','--config',\n                        'skip_children=true','--emit','stdout'],input=pair"):]
a=s.index('def check_gi():');b=s.index('def check_forwarding():')
s=s[:a]+'''def check_gc3():
    """No older candidate material or shader adaptation is used in this verifier."""
    src=D/'jobs/02/R3/G3'
    for name in ('gc3.json','gc3_deltas.json','gc3_production.json'):
        require((HERE/name).read_bytes()==(src/name).read_bytes(),'frozen input drift '+name)
    prod=json.loads((HERE/'gc3_production.json').read_text())
    require(patch.sha256((src/'probe.py').read_bytes()).hexdigest()==patch.PROBE and
            patch.sha256((src/'patch.py').read_bytes()).hexdigest()==prod['patch']=='a8d0bdc563be49d842976eba214eb89d2ebdbc89d834718cb3a935012917f9c2','G3 creator drift')
    tools=runpy.run_path(str(src/'probe.py'))
    engine=runpy.run_path(str(src/'patch.py'))
    fn=engine['_function']
    c03=runpy.run_path(str(D/'jobs/01/R2/C03/check.py'))['validate']
    sys.path.insert(0,str(D/'jobs/MSL/R2/M1'))
    import msl219
    groups,bases,seen={}, {}, set()
    for plane,i,sha,value in patch.pair_sources('GC3'):
        lib=patch.LIBS[i-1]
        raw=(D/'baseline/A1'/(lib+'.metal')).read_text()
        bases[lib]=raw
        groups.setdefault(plane,{})[lib]=value
        full=tools['diagnostic'](raw,plane[0],'M5-ID' if plane[-1]=='E' else 'G3-MAT')
        require(full==value==(src/'diagnostic/GC3'/plane/(lib+'.metal')).read_text()
                and sha==decode.hash_for(plane,i,'GC3'),'wrong GP candidate')
        require(c03(value.encode(),raw)==(True,''),'C03 rejected '+plane+' '+lib)
        require(re.findall(r'\\[\\[.*?\\]\\]',value)==re.findall(r'\\[\\[.*?\\]\\]',raw),'GC3 binding drift')
        require(value.count('g3_commit(obs, winner, _e41.d);')==1 and
                value.count('= scene_ray(')==2 and 'g3Unused' not in value,'invalid final commit or water entry')
        for sig in ('Bounce scene_ray','Bounce flying','Bounce air_intersection','Bounce terrainReturn',
                    'metal::float2 reflectedHit','metal::float3 water_radiance'):
            require(fn(raw,sig)==fn(value,sig),'shared body changed '+sig)
        seen.add(sha)
    require(len(seen)==20,'incomplete GC3 source matrix')
    for key,group in groups.items():
        for name,value in group.items():
            for sig in ('Bounce g3obs_flying','Bounce g3obs_air_intersection','CityHit g3obs_city_ray',
                        'CityHit g3obs_city_query','Bounce g3obs_terrainReturn'):
                require(fn(value,sig)==fn(groups['A-E'][name],sig),'asymmetric helper '+sig)
        notes=msl219.check_texts(bases,group)
        fails=[item for item in notes if item['level']=='FAIL']
        require(not fails,repr(fails[:4]))
        print('M1 GC3',key,'FAIL=0 WARN',dict(Counter(item['cat'] for item in notes if item['level']=='WARN')))
    for arm,mode,tag in (('G','on','GC3'),('GS','split','GCS3')):
        for i,lib in enumerate(patch.LIBS):
            raw=bases[lib]
            expected=engine['transform'](raw,mode)
            require(patch.sha256(expected.encode()).hexdigest()==patch.GC3_FORMAL[arm][i]==prod['production'][tag][str(i+1)],'formal drift')
            entry='metal::float3 city_reflection'
            require(expected.replace(fn(expected,entry),fn(raw,entry))==raw,'change outside city_reflection')
    with mock.object(Path,'is_symlink',lambda _:False), mock.object(Path,'exists',lambda p:p.parent.name=='G'), \\
            mock.object(Path,'read_bytes',lambda _:b'older candidate'):
        rejects(patch.reject_foreign_arms,HERE/'tmp')
    for old in ('G','GI','GC','GH'):
        rejects(list_guard,old)
    print('20/20 GC3 byte matches, C03 20/20, common water/flying/intersections intact, 10 formal hashes checked')


def list_guard(name):
    list(patch.pair_sources(name))


'''+s[b:]
s=s.replace('check_gi()', 'check_gc3()').replace('variant="GI"', 'variant="GC3"').replace("variant='G'","variant='GC3'")
p.write_text(s)
