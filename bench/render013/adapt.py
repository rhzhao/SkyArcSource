"""Keep SPIRV-Cross arithmetic intact. Replace only the standalone Metal stage ABI."""
import argparse
from pathlib import Path
import re


def fragment(src):
    kovik = 'fragment kovik_mask_fs_out kovik_mask_fs(' in src
    coords = []
    for kind, idx in [('float4',0),('float4' if kovik else 'float3',1)]:
        name, = re.findall(rf'{kind} (\w+) \[\[user\(locn{idx}\)\]\];',src)
        coords.append(name)
    result, = re.findall(r'float (\w+) \[\[color\(0\)\]\];',src)
    body, = re.findall(r'\bout = \{\};(.*?)\breturn out;',src,re.S)
    body=body.replace('in.'+coords[0]+'.','packed0.').replace('in.'+coords[1]+'.','packed1.')
    assert body.count('out.'+result+' = ')==1
    body=body.replace('out.'+result+' = ','return ')
    assert not re.search(r'\b(in|out)\.',body)
    if kovik:
        return """inline float kovik_mask(metal::float2 f, metal::float2 w, metal::float2 aa,
                        float avg, float blur) {
    using namespace metal;
    float4 packed0(f, w);
    float4 packed1(aa, avg, blur);""" +body.rstrip()+'\n}\n'
    return """inline float pane_mask(metal::float2 panes, metal::float2 w, metal::float2 pitch, float fp) {
    using namespace metal;
    float4 packed0(panes, w);
    float3 packed1(pitch, fp);""" +body.rstrip()+'\n}\n'


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('source',type=Path)
    p.add_argument('dest',type=Path)
    args=p.parse_args()
    args.dest.write_text(fragment(args.source.read_text()))
