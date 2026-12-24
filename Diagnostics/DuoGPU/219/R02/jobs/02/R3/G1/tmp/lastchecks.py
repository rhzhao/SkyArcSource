from pathlib import Path
p=Path('decode.py')
s=p.read_text().replace("g[168]==g[176]==0 and g[183]==","g[168]==g[176]==0 and g[177]==(1 if period==2 else 0) and g[183]==")
s=s.replace("        if src['loaded']:", """        check(not src.get('error') or (pos==4 and not src['loaded'] and lab['libs']['night']['loaded']),
              'unexpected compile error on selected library')
        if src['loaded']:""")
s=s.replace("and t['planar']==a['planar'] and a['planar'] in ('0','1') and a['hidden_sea']=='0',","""and t['planar']==a['planar'] and a['planar'] in ('0','1') and a['hidden_sea']=='0'
              and r['streaming'] in ('0','1') and min(int(a['uploads']),int(a['charged']),int(r['skips']))>=0,""")
p.write_text(s)
p=Path('pair.py')
s=p.read_text()
i=s.index("        winners=sum(");j=s.index("        if not meta[0]['nora']",i)
s=s[:i]+"""        report['winners'],report['status']=observation(m,hits,allow_empty_night)
"""+s[j:]
i=s.index("def compare(paths")
s=s[:i]+'''def observation(m,hits,allow_empty_night=False):
    winners=sum(hits[k] for k in KINDS[2:])
    if winners:
        return winners,'DIAGNOSTIC_ONLY'
    if m['period']==3:
        check(allow_empty_night and not m['nora'] and m['shot'] in (46,49)
              and hits['no_ray']==m['w']*m['h'] and hits['miss']==0,
              'only explicit all-no-ray night controls 46/49 are supported')
        return 0,'NIGHT_NEGATIVE_ONLY'
    check(not ((m['nora'] and m['shot']==4) or (not m['nora'] and m['shot'] in (7,21))),
          'empty eastern glass observation')
    return 0,'NO_WINNER'


'''+s[i:]
p.write_text(s)
p=Path('verify.py')
s=p.read_text().replace("streaming='0',scene='fixture'","streaming='0',skips='0',scene='fixture'").replace("    g[183]=23.","    g[177]=1. if period==2 else 0.\n    g[183]=23.")
s=s.replace("    for period,quality,lib,mixed in ((0,1,2,False)", "    for period,quality,lib,mixed in ((0,1,2,False)")
s=s.replace("        report=pair.compare(files,variant)", """        rejects(pair.compare,files,variant,222)
        report=pair.compare(files,variant,221)""")
s=s.replace("    print(variant, 'four full-size", """    blank=dict.fromkeys(pair.KINDS,0)
    blank['no_ray']=12
    for shot in (46,49):
        night=dict(period=3,shot=shot,nora=False,w=4,h=3)
        rejects(pair.observation,night,blank)
        require(pair.observation(night,blank,True)==(0,'NIGHT_NEGATIVE_ONLY'),'night negative')
        rejects(pair.observation,night,dict(blank,miss=1,no_ray=11),True)
    rejects(pair.observation,dict(night,shot=48),blank,True)
    rejects(pair.observation,dict(night,shot=4,nora=True,period=1),blank,True)
    rejects(pair.observation,dict(night,shot=21,period=1),blank,True)
    print('Explicit night 46/49 negative controls only, misses and empty east rejected')
    print(variant, 'four full-size""")
i=s.index("if __name__=='__main__':")
s=s[:i]+'''def check_native():
    import pair
    # Real native row count/stride with a tiny synthetic stream; no output image.
    w,h=decode.SIZES[2]
    class Rows:
        def __init__(self,plane):
            top,second=(0xe6000005,6.25) if plane[-1]=='E' else (0xc6000005,2.)
            self.row=struct.pack('<If',top,second)+struct.pack('<II',top&0xf0000000,0)*(w-1)
            self.crc=0
            self.remaining=h
        def read(self,n):
            if self.remaining:
                require(n==8*w,'q2 width')
                self.remaining-=1
                self.crc=zlib.crc32(self.row,self.crc)
                return self.row
            require(n==5,'q2 footer')
            return struct.pack('<I',self.crc)
    streams=[Rows(k) for k in pair.PLANES]
    sums=[]
    for stream in streams:
        crc=0
        for _ in range(h):
            crc=zlib.crc32(stream.row,crc)
        sums.append(crc)
    out=pair.compare_rows(streams,w,h,sums,(10,6,5))
    require(out['terrain']==h and out['no_ray']==(w-1)*h,'q2 native word mismatch')
    print('Synthetic q2 2853x2007 four full RG32 rows per scanline, 2007 terrain winners, CRC OK')


''' +s[i:]
s=s.replace('    check_decode()\n    check_metadata()', '    check_decode()\n    check_metadata()\n    check_native()')
p.write_text(s)
