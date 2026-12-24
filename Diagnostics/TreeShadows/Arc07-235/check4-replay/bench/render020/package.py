"""Verify both the restoration application and the lab without installing."""
import sys,os,plistlib,subprocess,hashlib
from pathlib import Path
p=Path(os.environ['Y'])
assert __debug__
def digest(b): return hashlib.sha256(b).hexdigest()
def verify(out,n,variants):
    for platform,exe in [('iPhoneOS','SkyArcApple'),('MacOSX','Contents/MacOS/SkyArcApple')]:
        app=out/platform/'SkyArc Apple.app'
        info=plistlib.loads((app/('Contents/' if platform=='MacOSX' else '')/'Info.plist').read_bytes())
        assert info['CFBundleVersion']==str(n) and info['CFBundleShortVersionString']=='0.10.20'
        assert info['CFBundleIdentifier']=='org.skyarc.flightlab.apple'
        if platform=='MacOSX':subprocess.run(['codesign','--verify','--deep','--strict',app],check=True)
        binary=app/exe
        b=binary.read_bytes()
        assert b'libswift' not in subprocess.check_output(['otool','-L',binary]).lower()
        assert b'__swift5_' not in b
        assert (variants/'A.metal').read_bytes() in b,platform
        assert (variants/'D.metal').read_bytes() in b,platform
        if n==192 and (variants/'N.metal').is_file():
            assert ((variants/'N.metal').read_bytes() in b) == (platform=='iPhoneOS'),platform
        if n==191:
            if platform=='iPhoneOS':
                assert all(t in b for t in (b'--traverse',b'ADZBNTVRWUIOPFXSK78CGHJLMEQY',b'SkyArc 020',b'entry_seq,phase_s,zero_s'))
            for k in (p/'phone191/graphics/src/apple/lab020').glob('*.metal'):
                assert k.read_bytes() in b, k.name
        else:
            for t in [b'--isolate',b'--traverse',b'--entrance',b'--flight-arm',b'SkyArc 020',b'entry_seq,phase_s,zero_s',b'--lab-arms',b'// split_',b'skyarc_pulse_keep',b'tree_daylight(']:
                assert t not in b,t
            for k in (p/'phone191/graphics/src/apple/lab020').glob('*.metal'):
                if k.name not in ('D.metal','Z.metal'):assert k.read_bytes() not in b,k.name
        print(n,platform,digest(b),str(binary))
if __name__=='__main__':
    verify(Path(sys.argv[1]),int(sys.argv[2]),Path(sys.argv[3]) if len(sys.argv)>3 else p/'variants')
