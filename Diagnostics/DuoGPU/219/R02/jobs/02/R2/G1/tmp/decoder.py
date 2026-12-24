from pathlib import Path
p=Path('decode.py')
s=p.read_text()
def r(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
r('import csv','import csv\nimport hashlib')
r("'cascade': (120,), 'other': (0,),","'cascade': (120,), 'deck_excluded': (121,),\n    'air_skin_excluded': (122,), 'other': (0,),")
r('    if tag == 0:\n', '    if tag in (121,122):\n        ok &= bits == (0xd0000000 | tag)\n    if tag == 0:\n')
r('def summarize(stream, width, height):','def summarize(stream, width, height, expected_crc=None):')
r("    check(not stream.read(1), 'extra bytes after GP image')","    check(not stream.read(1), 'extra bytes after GP image')\n    check(expected_crc is None or crc == expected_crc,'wrong GP frame receipt CRC')")
r("""            yield {'group':group, 'code':code, **{name:c[name] for name in COUNTS},
                   'weight_per_ray': c['weight_sum']/c['emitted'] if c['emitted'] else '',
                   'weight_per_visible': c['weight_sum']/c['visible'] if c['visible'] else ''}""","""            excluded = code in (121,122)
            scope = ('excluded_from_ray_counts' if excluded else 'sea_scene_ray_all_periods'
                     if code==118 else 'glass_water_only')
            yield {'group':group, 'code':code, 'scope':scope,
                   **{name:('' if excluded and name!='visible' else c[name]) for name in COUNTS},
                   'weight_per_ray': c['weight_sum']/c['emitted'] if c['emitted'] else '',
                   'weight_per_visible': c['weight_sum']/c['visible'] if c['visible'] and not excluded else ''}""")
r('def parse_header(line):','''def hash_for(plane, lib):
    if plane == 'D':
        return json.loads(Path(__file__).with_name('fingerprints.json').read_text())[str(lib)]['on']
    return json.loads(Path(__file__).with_name('g3.json').read_text())[plane][str(lib)]


def parse_header(line, plane='D'):''')
r("""    hashes = json.loads(Path(__file__).with_name('fingerprints.json').read_text())
    check(sha == hashes[lib]['on'], 'not the expected GP on library')""","""    check(line.endswith(b'\\n') and sha==hash_for(plane,lib), 'not the expected GP plane/library')""")
r('    return dict(run=run, serial=int(serial)', '    return dict(run=run, plane=plane, serial=int(serial)')
r("read_csv(folder/'flight.csv'), read_csv(base/'route218.csv')","read_csv(folder/'flight.csv'), read_csv(folder/'route218.csv')")
r("    check(cold or len(flight) == len(route), 'partial flight')","    check(len(flight)==len(route) and (not cold or serial==len(route)==1),'partial flight or wrong cold serial')")
r("""    if period in (0,1):
        check(int(meta['library']) == (1 if q == 2 else 2 + period), 'unexpected specialization')""","""    receipt, state, globals_f32 = check_receipt(path, meta, row, arm)""")
r("""        if extra:
            check(550 <= serial""","""        check(trace['planar']==arm['planar'] and trace['uploads']==arm['uploads']
              and trace['charged_bytes']==arm['charged'], 'telemetry/route mismatch')
        for j, field in enumerate(('cx','cy','cz')):
            expected = struct.unpack('<f',struct.pack('<f',globals_f32[84+j]+globals_f32[80+j]))[0]
            check(abs(float(trace[field])-expected)<=.00051, 'Nora camera does not match Globals')
        if extra:
            check(550 <= serial""")
r("""              and app['lab']['actual'] == 'GP', 'wrong Nora run')""","""              and app['lab']['actual']=='GP' and app['lab']['partial']==''
              and app['lab']['seal']==receipt['seal'] and app['quality']==q and app['period']==period,
              'wrong Nora run')
        active = [v for v in app['lab']['libs'].values() if v['id']==int(meta['library'])]
        check(len(active)==1 and active[0]['loaded'] is True and active[0]['origin']=='GP'
              and active[0]['sha256']==meta['library_sha256'] and not active[0]['note'],
              'wrong active Nora library')""")
r("""    return dict(meta, quality=q, planar=arm['planar'], streaming=row['streaming'])""","""    return dict(meta, quality=q, planar=arm['planar'], streaming=row['streaming'],
                payload_crc32=receipt['payload_crc32'], seal=receipt['seal'],
                town=state['town'], town_sha256=receipt['town_sha256'],
                trace_generation=state['trace']['generation'], inputs_sha256=fingerprint(state),
                status='DIAGNOSTIC_ONLY')""")
r("        totals = summarize(f, meta['w'], meta['h'])", "        totals = summarize(f, meta['w'], meta['h'],meta['payload_crc32'])")
r("    arm = read_csv(ref/'route218.csv')[index]", "    arm = read_csv(saved/'route218.csv')[index]")
r("        current = tuple(meta[k] for k in ('run','resources','quality','nora','cold'))","        current = tuple(meta[k] for k in ('run','resources','quality','nora','cold','trace_generation','seal'))")
r('def validate(path, meta):', '''def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def numbers(values, length):
    return (type(values) is list and len(values)==length and
            all(type(x) is int and 0<=x<2**32 for x in values))


def check_receipt(path, meta, row, arm):
    receipt=json.loads(path.with_suffix('.gp219.json').read_text())
    check(receipt['schema']=='GP219-R2' and receipt['same_command'] is True
          and receipt['cold'] is bool(meta['cold']) and numbers([receipt['payload_crc32']],1)
          and re.fullmatch('[0-9a-f]{16}',receipt['seal'])
          and all(receipt[k]==meta[k] for k in ('run','plane','resources','library_sha256','serial','shot')),
          'missing or mismatched GP receipt')
    state=receipt['inputs']
    lib=int(meta['library'])
    town=state['town']
    selection=state['selection']
    check(len(selection)==4 and all(type(x) is bool for x in selection),'invalid library selector evidence')
    day,clear,night,mixed=selection
    period=meta['period']
    # Use the real Scene predicates and availability for this exact command.
    # A future q2 specialization must carry that gate and matching route SHA.
    check(state['period']==period and state['quality']==int(row['quality'])
          and (not day or period in (0,1)) and (not clear or (day and period==1 and row['weather']=='0'))
          and (not (night or mixed) or period==3) and not (night and mixed)
          and lib==state['library']==(4 if night else 3 if clear else 2 if day else 1)
          and town==(5 if mixed else lib) and receipt['town_sha256']==hash_for(meta['plane'],town),
          'wrong period, mixed town or specialization')
    check(type(state['planar']) is bool and str(int(state['planar']))==arm['planar'] and
          state['uploads']==[int(arm['uploads']),int(arm['charged'])], 'mismatched planar/stream submissions')
    check(numbers(state['globals'],192) and numbers([state['camera']],1),'missing actual camera/Globals')
    g=struct.unpack('<192f',struct.pack('<192I',*state['globals']))
    check(all(math.isfinite(v) for v in g) and g[112:114]==(meta['w'],meta['h']) and
          g[119]==0 and g[172]==1 and g[87]==0 and g[182]==0 and
          all(abs(g[84+i]-float(row[k]))<=.00051 for i,k in enumerate(('x','y','z'))),
          'wrong camera, quality, RT or replay marker')
    trace=state['trace']
    check(type(trace['generation']) is int and trace['generation']>0
          and len(trace['city'])==5 and all(numbers(c,3) for c in trace['city'])
          and sum(c[0] for c in trace['city'])>0 and numbers(trace['vehicle'],2)
          and numbers(trace['terrain'],3) and trace['terrain'][0]>0
          and numbers(state['world'],5) and numbers(state['land'],3)
          and state['city'] and len(state['aircraft'])==5
          and all(numbers(c,3) for c in state['city']+state['aircraft'])
          and numbers(state['traffic'],2), 'missing Trace, AS, material, world or page identity')
    ids=[key for key,_ in state['active']]
    check(ids==sorted(set(ids)) and numbers(ids,len(ids))
          and all(numbers(c,3) for _,c in state['active']), 'duplicate/invalid streamed page')
    return receipt,state,g


def validate(path, meta):''')
p.write_text(s)
