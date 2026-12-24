exec(open('tmp/edit.py').read().split('change("patch.py"')[0])
change('verify.py',("p=parent/'01'/'R2'/'I2'/'duo-nora.py'","p=parent.parent/'packages/dev221c/proof/src/platform/Apple/duo-nora.py'"),('GROUP = 8190','GROUP = 8189\nCONTROLS="serial,lane,group,first,len,head,indexed,tail"'),('def check_merge(reader, serial, spans):','''def check_controls(reader,serial,lane,n,group):
    row=take(reader,f'control {serial}/{lane}/{group}')
    require(len(row)==8 and row[1]==lane and list(map(int,row[:1]+row[2:]))==
        [serial,group,group*GROUP,min(n-group*GROUP,GROUP),1,1,2],f'bad indexed control {serial}/{lane}/{group}')


def check_merge(reader, serial, spans, positive, controls):
    n=len(spans)+len(positive)
    for g in range(max(1,(n+GROUP-1)//GROUP)):
        check_controls(controls,serial,"VM",n,g)
    if serial==250:
        require(any(p[-1]>0 for p in positive),'missing VM port geometry')
    spans=[s+[0] for s in spans]+positive'''),('enumerate(spans or [[0]*7])','enumerate(spans or [[0]*8])'),('1,2,i,*span,0]', '1,2,i,*span]'),('v1, *, plan=None','v1, *, controls, plan=None'),('        spans=[]','''            check_controls(controls,serial,"VA",n,g)
        if vb is not None and n:
            for g in range((n+GROUP-1)//GROUP):
                for lane in ("VB-D","VB-I"):
                    check_controls(controls,serial,lane,n,g)
        spans=[]
        positive=[]'''),('''                # Only consecutive proposals for the identical immutable parent.
                if spans and spans[-1][1:5]==[i,page,tile,upload] and spans[-1][-1]==first:''','''                # The parent ledger above already forbids overlaps, holes within
                # a parent, and reordered inputs. Match an original A run.
                if spans and spans[-1][1:3]==[i,page] and spans[-1][4:6]==[upload,spans[-1][5]] and spans[-1][-1]==first:'''),('spans[-1][4:6]==[upload,spans[-1][5]]','spans[-1][4]==upload'),('            count += length//3','''            if merged is not None and serial==250 and not plane:
                positive.append([i,i+1,page,tile,upload,first,first+length,samples])
            count += length//3'''),('check_merge(merged,serial,spans)','check_merge(merged,serial,spans,positive,controls)'),('frames,v1,merged):','frames,v1,merged,controls):'),("expected={'v3.frames.csv'",'''require(meta['build']>=221,'need callback-aware I2')
    with (data/'nora.csv').open(newline='') as stream:
        callbacks=list(csv.DictReader(stream))
    require(len(callbacks)==COUNT and all(r['present_seen']=='1' for r in callbacks),'missing presentation callback')
    expected={'v3.controls.csv','v3.frames.csv\''''),("read('v1.frames.csv',V1),plan=plan", "read('v1.frames.csv',V1),controls=read('v3.controls.csv',CONTROLS),plan=plan"),('matching R2','matching 221c'))
change('test_proof.py',('    def check(self, vb=True):','''    def controls(self,vb=False,merge=False):
        for s,r in enumerate(self.route,1):
            n=r['batches']
            for g in range(max(1,(n+GROUP-1)//GROUP)):
                yield [s,'VA',g,g*GROUP,min(n-g*GROUP,GROUP),1,1,2]
            if vb and n:
                for g in range((n+GROUP-1)//GROUP):
                    for lane in ("VB-D","VB-I"):
                        yield [s,lane,g,g*GROUP,min(n-g*GROUP,GROUP),1,1,2]
            if merge:
                yield [s,'VM',0,0,3 if s==250 else int(n>0),1,1,2]

    def check(self, vb=True,controls=None):'''),('iter(self.v1))','iter(self.v1),controls=self.controls(vb) if controls is None else iter(controls))'),('    def test_complete(self):','''    def test_missing_indexed_or_wrong_lane(self):
        good=list(self.controls(True))
        for i in (0,1,2,-1):
            for col in (1,3,4,5,6,7):
                rows=good.copy()
                rows[i]=rows[i].copy()
                rows[i][col]='bad' if col==1 else 99
                with self.assertRaises(ValueError):self.check(controls=rows)
        with self.assertRaises(ValueError):self.check(controls=good[:-1])
        with self.assertRaises(ValueError):self.check(controls=good+good[-1:])

    def test_complete(self):'''),('        merged[0][6],merged[0][11]=2,6','''        merged[250:250]=[[250,0,1,2,1,1,2,2,6,101,3,6,5],[250,0,1,2,2,2,3,2,6,101,6,12,8]]
        merged[0][6],merged[0][11]=2,6'''),('merged=iter(merged))','controls=self.controls(merge=True),merged=iter(merged))'),('(0,12),(-1,3)','(0,12),(250,12),(-1,3)'))
