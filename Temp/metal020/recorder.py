from pathlib import Path
s=Path('bench/render019/phone/record.py').read_text()
s=s.replace('ASGWIHBDFCVPUOZJLMQRTKYEX','ADZBNTVRWUIOPFXSK78CGHJLMEQY').replace('189,','191,').replace('DFPURTKYEX','D78TPSK')
s=s.replace("['timing','stages','photos'","['entry','timing','stages','photos'")
s=s.replace("args=ap.parse_args()", """ap.add_argument('--entry',choices=('A','B','C'),default='A')
    ap.add_argument('--far-leg',type=int,default=9)
    args=ap.parse_args()
    if args.mode!='validate':
        if not time.time() < min(int(os.environ['STOP_AT']),1797610380) - 100:
            ap.error('Outside this run')
        ids=[int(i) for i in args.shots.split(',')]
        assert all(29<=i<=42 for i in ids) or not set(args.arms)&set('BF')
        assert all(43<=i<=56 for i in ids) or not set(args.arms)&set('NXO')
        assert 0<=args.far_leg<=13 and 1<=args.series<=61""")
s=s.replace("    if args.mode in ('city','sweep'):", """    if args.mode=='entry':
        assert args.arms in ('A','D')
        cmd[cmd.index('--duo')+1]='timing'
        cmd[cmd.index('--isolate'):]=['--entrance',args.entry,'--flight-arm',args.arms,'--far-leg',str(args.far_leg)]
    elif args.mode in ('city','sweep'):""")
s=s.replace('series=args.series)','series=args.series,entry=args.entry,far_leg=args.far_leg)')
s=s.replace('finish=time.monotonic()+1300','finish=time.monotonic()+min(1300,min(1797610380,int(os.environ["STOP_AT"]))-time.time()-60)')
s=s.replace("    if mode=='sweep':","""    if mode=='entry':
        assert 'Apple A20 Pro GPU' in (path/'launch.log').read_text(errors='replace')
        assert len(list(csv.DictReader((data/'entrance.csv').open())))==len(ids)
        assert rows and all(r['entry']==run['entry'] and r['variant']==run['arms'] and r['status']=='4' and r['interrupted']=='0' and r['rt']==r['quality']==r['fx']=='1' for r in rows)
        assert all(r['id']==ids[int(r['entry_seq'])] for r in rows)
        print('Validated entry',len(rows),ids)
        return
    if mode=='sweep':""")
s=s.replace("set('03 06 07 11 12 13 14 17 20 21 25 26 27 28 31 34 35 39 42 48 49 53 54 55 56'.split())", "{f'{n:02}' for n in range(1,57) if (n-1)%14 in (0,2,5,6,7,8,9,10,11,12,13)}")
s=s.replace("{'03':3.5,'14':7.85","{'01':5.,'08':2.2,'09':2.5,'10':2.,'03':3.5,'14':7.85")
Path('bench/render020/phone/record.py').write_text(s)
