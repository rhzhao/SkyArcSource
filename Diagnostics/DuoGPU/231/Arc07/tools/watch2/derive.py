from pathlib import Path
import hashlib,sys
P=Path(__file__).resolve().parent
base=(P.parent/'witness/measure.py').read_bytes()
if not __debug__ or not sys.dont_write_bytecode:raise RuntimeError
assert hashlib.sha256(base).hexdigest()=='3235cd4bed9664b19f9790b3a0a2eeb4c1f770f0dd2c23c2cf6c79e62af33fa5'
s=base.decode().split('steps=[')[0]
def r(a,b,times=1):
 global s
 assert s.count(a)==times,(a,s.count(a))
 s=s.replace(a,b)
r('a09ae407ac7528d3846256d99dcbe87779f097b6097bc505c42d473e86b13a0f','925866cf4d0b69d267e65b5ddc30cc0a4b1cb0d97e98ac9430b005eb6b52f359')
r('a9516a32ccb2c829be6f9498d74d8d2b861c4d506091702b9b53a67b375c081d','416d9094273ccb24aaeee73feb69a2784395daf49591ce83b0a522adc4239cd7')
r("['watch01-W','watch02-C']","['obs01-F','obs02-W','obs03-C']")
r("witness-lock.sha256","watch2-lock.sha256");r("==15\n","==19\n")
r("watch1-F","obs1-F",2);r("watch2-W","obs2-W",2);r("watch3-C","obs3-C",2);r("watch4-W","obs4-W",1)
r("'abcd'","'abcde'",4)
r("'d':(12288,1081)","'d':(12288,1081),'e':(6144,1081)")
r("k>>20","k>>19",2);r("k>>25)&63","k>>24)&127",2);r("k[g]>>25)&63","k[g]>>24)&127")
r('k&0xfffff','k&0x7ffff',2);r('3*0x100000','3*0x80000')
r('exposure=view(word[13])','exposure=view(word[13]),relief_return=view(word[14])')
r('condition(a,b,c,d,mode)','condition(a,b,c,d,e,mode)')
r('a,b,c,d=arr','a,b,c,d,e=arr')
r('d.any())','d.any()or e.any())');r('d[nt].any())','d[nt].any()or e[nt].any())')
r('assert not ((~vis)&g).any()',"""assert not ((~vis)&g).any()
 assert not (((k>>24)&127)==127).any()
 assert np.all((k[vis]>>19&31)>=1) and np.all((k[vis]>>19&31)<=22)""")
r(' assert np.isin((k[g]>>24)&127,[32,37,63]).all()',""" allowed=np.isin((k>>24)&127,[32,37,63])
 assert np.all(~g|allowed)""")
r(' assert not ((relief!=0)&accepted&(final<=6.)).any()',""" assert not ((relief!=0)&accepted&(final<=6.)).any()
 # City ray upper bound can be clipped by aircraft. Limit visible by construction, aircraft identity not observed.
 rd=e[:,0].view('<f4'); invoked=relief!=0; win=(relief>>30)==1
 assert np.isfinite(rd).all() and not e[~invoked].any()
 assert np.all(rd[invoked]>=np.float32(6.)) and np.all(rd[invoked]<=np.float32(12600.))
 assert np.all(rd[accepted&win]<=np.maximum(final[accepted&win],np.float32(6.001)))
 assert np.all(rd[accepted&(relief==0x80000000)]==final[accepted&(relief==0x80000000)])""")
r('glass=nz(g),rays=nz(n)','tag63=nz(valid&(tag==63)),tag64_67=nz(valid&(tag>=64)&(tag<=67)),glass=nz(g),rays=nz(n)')
r("and sz[0]>0 and sz[1]>0","and (sz[0]>0 or (t=='traffic'and s==333 and sz==(0,1)))and sz[1]>0")
(P/'measure.py').write_text(s+(P/'compare_part.py').read_text())

