from pathlib import Path
p=Path('decode.py')
s=p.read_text()
i=s.index('    return receipt,state,g')
s=s[:i]+'''    light,mirror,leaf=state['shadow'],state['mirror'],state['foliage']
    check((light is not None)==(period in (0,1))==(leaf is not None) and
          (mirror is not None)==state['planar'], 'missing/unexpected light or mirror encoder')
    if light is not None:
        check(light['generation']==trace['generation'] and light['globals']==state['globals'],
              'stale light bindings')
        check(leaf['center']==state['globals'][188:192] and leaf['clear'] is clear and
              leaf['specialized'] is day and leaf['trees']==state['world'][1],
              'unexpected foliage inputs')
        active=dict(state['active'])
        check(all(key in active and active[key]==c for key,c in leaf['casters']) and
              len({k for k,_ in leaf['casters']})==len(leaf['casters']), 'stale foliage page')
    if mirror is not None:
        words=mirror['globals']
        check(mirror['generation']==trace['generation'] and numbers(words,192) and words[87]==0x3f800000,
              'missing or stale mirror binding')
        # Only VP, inverse VP, reflected eye height and origin.w may differ.
        check(all(a==b for i,(a,b) in enumerate(zip(state['globals'],words)) if i>=32 and i not in (81,87)),
              'mirror not from the same pose/scene')
        height=struct.unpack('<f',struct.pack('<f',-2*g[85]-g[81]))[0]
        check(struct.unpack('<f',struct.pack('<I',words[81]))[0]==height,'wrong reflected eye')
''' +s[i:]
p.write_text(s)
p=Path('verify.py')
s=p.read_text()
s=s.replace("    receipt=dict(schema='GP219-R2'", """    reflected=globals_bits.copy()
    reflected[87]=0x3f800000
    stamp.update(shadow=dict(generation=1,globals=globals_bits.copy()) if period<2 else None,
                 mirror=dict(generation=1,globals=reflected),
                 foliage=dict(center=[0]*4,clear=lib==3,specialized=lib in (2,3),trees=2,
                              casters=[[0,[4,5,6]]]) if period<2 else None)
    receipt=dict(schema='GP219-R2'""")
s=s.replace("        for obj,k,v in ((receipt,'same_command',False),","""        for obj,k,v in ((receipt['inputs']['mirror'],'generation',2),
                         (receipt['inputs']['shadow']['globals'],32,4),
                         (receipt['inputs']['foliage'],'casters',[[0,[1,1,1]]]),
                         (receipt,'same_command',False),""")
s=s.replace("stale resource/command, camera, page and generation", "stale resource/command, shadow, foliage, mirror, camera, page and generation")
p.write_text(s)
