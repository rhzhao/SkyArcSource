from pathlib import Path
p=Path('verify.py')
s=p.read_text().replace('import runpy','import re\nimport runpy')
s=s.replace("PAGES = 'serial,page", """FRAMES='serial,pages,parents,draws,uploads,parent_hash,a_hash'
V1='serial,arm,pages,compact,parents,draws,batches,candidates,tris,candidate_tris,uploads,parent_hash,a_hash,merged_hash,valid'
PAGES = 'serial,page""")
s=s.replace('def scan(route, rows, groups, vb, period, quality, flight, pages):','def scan(route, rows, groups, vb, period, quality, flight, pages, frames, v1):')
s=s.replace('    uploaded=None','    uploaded=identity=None')
s=s.replace('        window = 6.18', '''        led=take(frames,f'A {serial}')
        require(len(led)==7 and all(re.fullmatch('[0-9a-f]{16}',x) for x in led[4:]),f'invalid A digest {serial}')
        frame,np,parents,draws=map(int,led[:4])
        require(frame==serial and np==len(FROZEN)+1 and parents>=sum(x[0] for x in counts)
                and sum(x[1] for x in counts)<=draws<=parents,f'incomplete A ledger {serial}')
        if identity is None:
            identity=led[4]
        require(identity==led[4],f'upload identity changed {serial}')
        submitted=take(v1,f'V1 {serial}')
        require(len(submitted)==15 and submitted[1]=='VO' and tuple(map(int,submitted[:1]+submitted[2:10]))==
                (serial,np,len(FROZEN),parents,draws,n,expected,tris,cut) and
                submitted[10:]==led[4:]+[led[-1],'1'],f'V1 A sequence mismatch {serial}')
        window = 6.18''')
s=s.replace('for reader in (groups,rows,vb,pages):','for reader in (groups,rows,vb,pages,frames,v1):')
s=s.replace("expected={'v3.pages.csv'", "expected={'v3.frames.csv','v3.pages.csv'")
s=s.replace('    for name in expected:', "    for name in expected|{'v1.frames.csv'}:")
s=s.replace("flight,read('v3.pages.csv',PAGES))", "flight,read('v3.pages.csv',PAGES),\n                    read('v3.frames.csv',FRAMES),read('v1.frames.csv',V1))")
p.write_text(s)
p=Path('test_proof.py')
s=p.read_text().replace('        self.flight=[]','        self.flight=[]\n        self.frames=[]\n        self.v1=[]')
s=s.replace('            self.flight.append(', '''            self.frames.append([s,23,1,1,'1'*16,'2'*16,'3'*16])
            self.v1.append([s,'VO',23,22,1,1,3,1,4,1,'1'*16,'2'*16,'3'*16,'3'*16,'1'])
            self.flight.append(''')
s=s.replace('self.flight,iter(self.pages))','self.flight,iter(self.pages),iter(self.frames),iter(self.v1))')
s=s.replace('        self.rows[-3:]=', '        self.v1[-1][6:10]=[n,0,n,0]\n        self.rows[-3:]=');s=s.replace('self.vb,self.pages):','self.vb,self.pages,self.frames,self.v1):')
s=s.replace('                (self.pages[0],2,0)',"""                (self.v1[-1],13,'e'*16),(self.v1[2],10,'4'*16),(self.v1[4],14,'0'),
                (self.frames[7],5,'3'*16),(self.frames[12],6,'f'*16),
                (self.pages[0],2,0)""")
s=s.replace('        self.pages[1][7]=2','        self.pages[1][7]=self.v1[0][4]=self.frames[0][2]=2')
s=s.replace('        self.pages[1][8]=2','        self.pages[1][8]=self.v1[0][5]=self.frames[0][3]=2')
s=s.replace("        with self.assertRaisesRegex(ValueError,'insufficient V-A')", "        for row in self.v1:row[7]=row[9]=0\n        with self.assertRaisesRegex(ValueError,'insufficient V-A')")
p.write_text(s)
p=Path('test_receipt.py')
s=p.read_text().replace("    write_rows(data/'v3.pages.csv'", """    write_rows(data/'v3.frames.csv',verify.FRAMES,src.frames)
    write_rows(data/'v1.frames.csv',verify.V1,src.v1)
    write_rows(data/'v3.pages.csv'""")
p.write_text(s)
