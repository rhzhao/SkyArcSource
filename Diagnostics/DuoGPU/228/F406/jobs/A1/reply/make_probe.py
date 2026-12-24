"""Detached, compile-only MSL test. Material IDs are raw float32 bit patterns."""
import json
import struct
from verify import ROOT, F, REFS, LIBS, check, digest, read_json

PROBE=ROOT/'probe'
def bits(value):
    return struct.unpack('<I',struct.pack('<f',value))[0]

def capture(src, tags):
    start=src.index('fragment facade_fsOutput facade_fs(\n')
    fragment=src[start:src.index('\n}',start)+2]
    check(fragment.count('f1_landscape(')==1 and fragment.count('    f_2.part = 3.5;')==1,'bad caller')
    check('[[buffer(21)]]' not in fragment,'probe slot occupied')
    probe=fragment.replace('fragment facade_fsOutput facade_fs(', 'fragment metal::uint4 f406_capture(')
    probe=probe.replace('\n) {','\n, constant uint& sampleID [[buffer(21)]]\n) {')
    probe=probe.replace('    Surface _e4 = f_2;', '''    if (sampleID < 31u) {
        f_2.paint.w = as_type<float>(f406_tags[sampleID]);
    }
    Surface _e4 = f_2;''')
    probe=probe.replace('return facade_fsOutput { _e5 };','return as_type<metal::uint4>(_e5);')
    check('[[buffer(21)]]' in probe and 'return as_type<metal::uint4>(_e5);' in probe,'bad export')
    values=', '.join(f'0x{bits(value):08x}u' for value in tags)
    return src+'\n// Offline diagnostic fragment, never deploy or benchmark.\nconstant uint f406_tags[31] = { '+values+' };\n'+probe+'\n'

def main():
    tags=[0.0,-0.0,40.,46.,48.,37.,32.,33.,43.,40.25,46.25,47.75,0.25,
          61.,65.,39.,45.,25.,47.,44.,67.,26.,50.,38.,42.,1.,5.,24.,28.,31.,64.]
    check(len(set(map(bits,tags)))==len(tags)==31,'duplicate tag')
    check(set(map(float,read_json(ROOT.parent/'census.json')['by_paint']))<=set(tags),'old town tag missing')
    manifest={'cases':[{'sampleID':i,'raw':x,'bits':f'{bits(x):08x}'} for i,x in enumerate(tags)],
              'sampleID_31':'actual fragment input','execution':'compile only','files':{}}
    for arm,base in {'F':F,'R3':ROOT/'R3','A1':ROOT/'A1'}.items():
        out=PROBE/arm
        out.mkdir(exist_ok=True)
        for lib in LIBS:
            name=lib+'.metal'
            source=(base/name).read_bytes()
            check(source==(REFS.get(arm,F)/name).read_bytes(),arm+' '+lib)
            data=capture(source.decode(),tags).encode()
            check(data.startswith(source),'base changed')
            check((b'a1_nora_' in data)==(arm=='A1'),'bad arm')
            path=out/(lib+'.msl')
            path.write_bytes(data)
            manifest['files'][str(path.relative_to(ROOT))]={'input':digest(source),'probe':digest(data)}
    manifest['delta_sha']=digest((PROBE/'delta.msl').read_bytes())
    (PROBE/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
if __name__=='__main__':main()
