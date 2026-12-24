from pathlib import Path
p=Path('verify.py')
s=p.read_text().replace('import json','import json\nimport os')
s=s.replace("I2 = Path(__file__).resolve().parents[3] / '01/R1/I2/duo-nora.py'",'''HERE=Path(__file__).resolve().parent
FROZEN=runpy.run_path(str(HERE/'inventory.py'))['FROZEN']


def i2_path(path=None):
    given=path or os.getenv("V3_I2")
    if given:
        p=Path(given).expanduser()
        p=p/'duo-nora.py' if p.is_dir() else p
        if not p.is_file():
            raise ValueError('invalid I2 validator path')
        return p.resolve()
    for parent in HERE.parents:
        if parent.name=='jobs':
            p=parent/'01'/HERE.parent.name/'I2'/'duo-nora.py'
            if p.is_file():
                return p
    raise ValueError('specify --i2 PATH or V3_I2')''')
s=s.replace("plane,samples'","plane,samples,generation'\nPAGES = 'serial,page,generation,parents,indices,width,main_width,selected,draws'")
s=s.replace('def scan(route, rows, groups, vb, period, quality):','def scan(route, rows, groups, vb, period, quality, flight, pages):')
s=s.replace('len(route) == COUNT','len(route) == len(flight) == COUNT')
s=s.replace('    dims = (1536,1081,2+period) if quality==1 else (2853,2007,1)','    uploaded=None\n    draw_total=0')
s=s.replace("and n>=0, f'wrong frame {serial}')","""and 0<n<=sum(ix//3 for _,ix in FROZEN), f'wrong frame {serial}')
        f=flight[serial-1]
        dims=int(f['w']),int(f['h']),int(r['library'])
        require(2<=dims[0]<=8192 and 0<dims[1]<=8192 and dims[2] in (1,2,3)
                and int(f['period'])==period and int(f['quality'])==quality, f'bad frame metadata {serial}')
        snapshot=[]
        counts=[]
        for p,(ntiles,nindex) in enumerate(FROZEN,1):
            info=take(pages,f'page {serial}/{p}')
            frame,page,gen,tiles,indices,width,main,selected,draws=map(int,info)
            require((frame,page,tiles,indices)==(serial,p,ntiles,nindex)
                    and 0<gen<2**64 and width==4 and main==(2 if p==3 else 4)
                    and 0<=draws<=selected<=tiles and bool(draws)==bool(selected),
                    f'wrong upload {serial}/{p}')
            snapshot.append(gen)
            counts.append([selected,draws])
            draw_total+=draws
        if uploaded is None:
            uploaded=snapshot
        require(len(set(snapshot))==len(snapshot) and snapshot==uploaded, f'old or reused generation {serial}')""")
s=s.replace('        old, ticket = None, None','        old, ticket = None, None\n        kept=suffix=False')
s=s.replace('first, length, plane, samples =','first, length, plane, samples, upload =')
s=s.replace('and 0<=page and 0<=tile and 0<=parent<=first','''and 1<=page<=len(FROZEN) and 0<=tile<FROZEN[page-1][0]
                    and end<=FROZEN[page-1][1] and upload==snapshot[page-1] and 0<=parent<=first''')
s=s.replace('                require(first==parent','                counts[page-1][0]-=1\n                require(first==parent')
s=s.replace('            old = (page,tile,parent,end,first+length)','''            if not old or (page,first)!=(old[0],old[4]):
                counts[page-1][1]-=1
                kept=suffix=False
            if plane:
                suffix|=kept
            else:
                require(not suffix,'interior skip '+loc)
                kept=True
            old = (page,tile,parent,end,first+length)''')
s=s.replace('            gen, frame, view, table, index, solid, hide, reason, level =','            gen, frame, view, table, index, target, hide, reason, level =')
s=s.replace(' and solid in (0,1)',' and target in (0,1)').replace('require(solid and','require(target and')
s=s.replace('        require((not old or old[3]==old[4])','        require(all(x==[0,0] for x in counts),f\'missing parent or wrong A draws {serial}\')\n        require(old and old[3]==old[4]')
s=s.replace('for reader in (groups,rows,vb):','for reader in (groups,rows,vb,pages):')
s=s.replace('return dict(frames=COUNT,slots=total,','return dict(frames=COUNT,slots=total,compact_a_draws=draw_total,')
s=s.replace('def verify(run, vb=False):','def verify(run, vb=False, i2=None):\n    run=Path(run)')
s=s.replace('runpy.run_path(str(I2))','runpy.run_path(str(i2_path(i2)))')
s=s.replace("expected={'v3.rows.csv'", "expected={'v3.pages.csv','v3.rows.csv'")
s=s.replace("require(digest(data/name)==receipt['hashes']['data/'+name]", "require(not (data/name).is_symlink() and digest(data/name)==receipt['hashes'].get('data/'+name)")
s=s.replace("        return scan(route,", "        flight=list(csv.DictReader(stack.enter_context((data/'flight.csv').open(newline=''))))\n        return scan(route,")
s=s.replace("meta['period'],meta['quality'])","meta['period'],meta['quality'],flight,read('v3.pages.csv',PAGES))")
s=s.replace("    args=parser.parse_args()", "    parser.add_argument('--i2',type=Path,help='Path to matching R2 duo-nora.py or its directory')\n    args=parser.parse_args()").replace('verify(args.run,args.vb)','verify(args.run,args.vb,args.i2)')
p.write_text(s)
p=Path('test_proof.py')
s=p.read_text().replace('from verify import COUNT, GROUP, scan','from verify import COUNT, GROUP, FROZEN, scan')
s=s.replace('        self.vb=[]','        self.vb=[]\n        self.pages=[]\n        self.flight=[]').replace('dict(serial=s,arm=', 'dict(serial=s,library=3,arm=')
s=s.replace('            self.groups.append([s,1,1536', '''            self.flight.append(dict(w=1536,h=1081,period=1,quality=1))
            for page,(tiles,indices) in enumerate(FROZEN,1):
                self.pages.append([s,page,page+99,tiles,indices,4,2 if page==3 else 4,int(page==2),int(page==2)])
            self.groups.append([s,1,1536''')
s=s.replace('0,3,4,0],[s,1','0,3,4,0,101],[s,1').replace('3,3,0,5],[s,2','3,3,0,5,101],[s,2').replace('6,6,0,8]])','6,6,0,8,101]])')
s=s.replace('if vb else None,1,1)','if vb else None,1,1,self.flight,iter(self.pages))')
s=s.replace('    def test_empty_frame_needs_controls(self):','    def test_empty_frame_with_controls_fails(self):')
s=s.replace("        self.assertEqual(self.check()['slots'],3*(COUNT-1))","        self.pages[1][-2:]=[0,0]\n        with self.assertRaises(ValueError): self.check()")
s=s.replace('[[COUNT,i,1,1,0,n*3,i*3,3,0,3]', '[[COUNT,i,2,1,0,n*3,i*3,3,0,3,101]')
s=s.replace('for records in (self.route,self.rows,self.groups,self.vb):','for records in (self.route,self.flight,self.rows,self.groups,self.vb,self.pages):')
s=s.replace('                (self.rows[0],9,1)', '''                (self.pages[0],2,0),(self.pages[0],2,101),(self.pages[2],6,4),
                (self.pages[-1],2,2**32+121),(self.pages[-1],3,17),(self.pages[1],7,2),
                (self.pages[1],8,0),(self.rows[1],10,111),(self.flight[-1],'w',1280),
                (self.rows[0],9,1)''')
s=s.replace('    def test_no_vacuous_approval(self):','''    def test_actual_route_metadata(self):
        for f,g,r in zip(self.flight,self.groups,self.route):
            f.update(w=1700,h=900)
            r['library']=1
            g[2:5]=[1700,900,1]
        self.assertEqual(self.check()['compact_a_draws'],COUNT)
        self.groups[-1][4]=3
        with self.assertRaises(ValueError):self.check(False)

    def test_no_interior_skip_across_parent_boundary(self):
        r=self.rows[:3]
        r[0][8]=0
        r[1][8:10]=[1,0]
        r[0][5]=r[1][5]=6
        r[2][3:5]=[7,6]
        self.pages[1][7]=2
        with self.assertRaisesRegex(ValueError,'interior skip'): self.check(False)
        r[2][4:7]=[9,15,9]
        self.pages[1][8]=2
        self.check(False)

    def test_no_vacuous_approval(self):''')
p.write_text(s)
p=Path('test_receipt.py')
s=p.read_text().replace('verify.I2.parent','verify.i2_path().parent').replace('verify.I2.with_name','verify.i2_path().with_name')
s=s.replace("    write_rows(data/'v3.rows.csv'", "    write_rows(data/'v3.pages.csv',verify.PAGES,src.pages)\n    write_rows(data/'v3.rows.csv'")
s=s.replace("    with (data/'v3.rows.csv').open('a') as stream:", """    marker=data/'v3.invalid'
    marker.write_text('fixture interruption')
    try: verify.verify(root,vb,i2=verify.i2_path().parent)
    except ValueError as e: assert 'invalidated' in str(e)
    else: raise AssertionError('interrupted run accepted')
    marker.rename(root/'fixture-abort-marker')
    with (data/'v3.rows.csv').open('a') as stream:""")
p.write_text(s)
