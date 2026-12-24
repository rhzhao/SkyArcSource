from pathlib import Path
p=Path('decode.py'); s=p.read_text().replace('import argparse','import argparse\nfrom gc3_sources import SUN_BITS,validate_sources')
s=s.replace("    for pos,name in enumerate(LIBS):","""    check(lab['libs']['nocturnal']['loaded'] != lab['libs']['night']['loaded'],'night PSO exclusivity')
    for pos,name in enumerate(LIBS):""")
s=s.replace("src['id']==pos and type(src['loaded']) is bool and src['note']==''","type(src['id']) is int and src['id']==pos and type(src['loaded']) is bool and isinstance(src['note'],str)").replace("check(src['origin']==('GP'", "check(not src['note'] and src['origin']==('GP'").replace("pos not in (0,1,lib,town) and src['origin']=='-'","pos not in (0,1,2,3,lib,town) and (not src['note'] or pos==4) and src['origin']=='-'")
i=s.index('    # Use the real Scene'); j=s.index("          and lib==",i)
s=s[:i]+"""    q=int(row['quality'])
    full=receipt['lab']['libs']['nocturnal']['loaded']
    # Frozen Scene::use_daylight/use_clear_dusk/use_night_town, mobile RT.
    check(all(type(state[k]) is int for k in ('period','quality','library','town','camera'))
          and state['period']==period and state['quality']==q and row['weather']=='0'
          and selection==[q==1 and period<2,q==1 and period==1,
                          q==1 and period==3 and full,q==1 and period==3 and not full]
"""+s[j:]
s=s.replace("g[119]==0 and g[172]==1 and g[87]==0 and g[182]==0 and","""state['camera']==0 and g[119]==0 and g[172:174]==(1,1) and g[87]==0 and g[182]==0 and
          g[103]<=.5 and g[150]>=-5. and g[168]==g[176]==0 and g[183]==(23 if period==2 else 0) and
          tuple(state['globals'][88:92])==SUN_BITS[period] and""")
s=s.replace('    return receipt,state,g',"""        rev=struct.unpack('<192f',struct.pack('<192I',*words))
        def f32(x):
            return struct.unpack('<f',struct.pack('<f',x))[0]
        check(all(map(math.isfinite,rev)) and rev[:4]==g[:4] and rev[4:8]==tuple(-v for v in g[4:8])
              and rev[8:12]==g[8:12] and all(rev[12+i]==f32(g[12+i]+f32(-2*g[85]*g[4+i]))
                                           for i in range(4)), 'wrong mirror VP')
    validate_sources(state)
    return receipt,state,g


def timeline(flight,route,trace,meta):
    poses=[]
    for i,(r,a,t) in enumerate(zip(flight,route,trace)):
        tick=i-60
        shot=1+sum(2*tick>=u+v for u,v in zip(SHOTS,SHOTS[1:]))
        check(int(a['serial'])==int(t['serial'])==i+1 and int(t['id'])==int(r['id'])==shot
              and r['t']==t['t'] and abs(float(r['t'])-tick/30)<.00001 and
              int(t['shot'])==int(tick in SHOTS) and t['aircraft']=='Arc07',
              f'Nora timeline drift at {i+1}')
        check(all(r[k]=='0' for k in ('interrupted','low_power','mist_test','full_mirror','weather'))
              and all(r[k]==flight[0][k] for k in ('quality','period','w','h','out_w','out_h','fx'))
              and all(a[k]=='GP' for k in ('requested','actual','arm','library_origin'))
              and all(a[k]==meta[k] for k in ('library','library_sha256','resources'))
              and t['uploads']==a['uploads'] and t['charged_bytes']==a['charged']
              and t['planar']==a['planar'] and a['planar'] in ('0','1') and a['hidden_sea']=='0',
              f'Nora route drift at {i+1}')
        pose=[r[k] for k in 'id period t x y z speed mach bank yaw pitch quality rt fx w h out_w out_h weather'.split()]
        pose+=[t[k] for k in 'cx cy cz gear shot throttle planar'.split()]
        check(all(math.isfinite(float(x)) for x in pose),'invalid flight data')
        poses.append(pose+[r['scene'],t['aircraft']])
    return fingerprint(poses)""")
s=s.replace("    if meta['nora']:\n        trace = read_csv(base/'nora.csv')","""    check(arm['hidden_sea']=='0', 'hidden sea override')
    path_sha=None
    if meta['nora']:
        trace = read_csv(base/'nora.csv')""")
s=s.replace('        trace = trace[serial-1]',"""        check(period in (0,1),'unsupported Nora period')
        path_sha=timeline(flight,route,trace,meta)
        trace = trace[serial-1]""")
s=s.replace("and app['lab']['libs']==receipt['lab']['libs']", """and app['rows']==690 and app['interrupted'] is False and app['selectors']==1 and app['recovery'] is False
              and app['lab']==receipt['lab']""")
s=s.replace("        if '--gp219-plane' in args:","""        if args:
            check(args.count('--experiment219')==1 and args[args.index('--experiment219')+1]=='GP'
                  and '--meter-recover' not in args and args.count('--gp219-east-window')<=1
                  and (not extra or '--gp219-east-window' in args),'wrong launch selector')
            check(('--gp219-plane' in args)==(meta['plane']!='D'),'missing or unexpected requested plane')
        if '--gp219-plane' in args:""")
s=s.replace("                trace_generation=state['trace']['generation'],", """                install_serial=state['sources']['installed']['serial'],path_sha256=path_sha,
                vehicle_triangles=state['trace']['vehicle_triangles'],
                trace_generation=state['trace']['generation'],""")
p.write_text(s)
