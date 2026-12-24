#!/usr/bin/env python3
"""Test a real CompositorLayer, then a separate simulated pair on the same GPU."""
from array import array
from pathlib import Path
import argparse
import json
import math
import os
import re
import secrets
import statistics
import struct
import subprocess
import time
import zlib

BUNDLE = 'org.skyarc.flightlab'
NAMES = ('272-hangar','273-immersive','274-lean','275-left','276-instruments','277-eye-left','278-eye-right')


def png(path, width, height, pixels):
    def chunk(tag, data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
    stride = width*4
    raw = b''.join(b'\0'+pixels[i:i+stride] for i in range(0,len(pixels),stride))
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>2I5B',width,height,8,6,0,0,0))+
                     chunk(b'IDAT',zlib.compress(raw,4))+chunk(b'IEND',b''))


def audit(folder, token, out):
    log=(folder/f'immersive-{token}.log').read_text()
    assert not re.search('gpu-error|unexpected projection|fatal|open-error|ARKit error',log)
    assert 'ended frames 75' in log
    assert 'tracking provider true' in log
    frames = re.findall(r'present (\d+) tick (\d+) views (\d+) split (\w+) ipd (\S+) tracked (\w+) head (.*?) front (.*?) pages (\d+)',log)
    by_frame={int(f[0]):f for f in frames}
    assert all(f[5]=='true' and (f[2]=='1' or f[3]=='true') for f in frames)
    assert all(by_frame[i][1]=='488' for i in (0,10,20,30,40))
    assert len({by_frame[i][7] for i in (0,20,30)})==3
    assert '-0.105' in by_frame[10][6] and int(by_frame[70][1])>488
    assert re.search(r'present 70 .* state [15] route 1',log)
    assert by_frame[50][-1]=='0' and by_frame[59][-1]=='4'
    pair = re.search(r'pair QA tick 488 width (\d+) height (\d+) ipd 0.064 fx (\S+) depthA (\S+) depthB (\S+)',log)
    w,h=map(int,pair.groups()[:2])
    fx,a,b=map(float,pair.groups()[2:])
    colors,depths=[],[]
    for i,side in enumerate(('L','R')):
        stem=folder/f'test-{token}-{side}'
        color=stem.with_suffix('.rgba').read_bytes()
        depth=array('f',stem.with_suffix('.depth').read_bytes())
        assert len(color)==4*w*h and len(depth)==w*h
        assert all(0<=z<=1 for z in depth) and max(depth)>.05 and min(depth)<.001
        assert min(color[3::4])==255
        colors.append(color)
        depths.append(depth)
        png(out/f'{NAMES[5+i]}.png',w,h,color)
    # Project left-hand near fragments to their expected x in the right
    # view with the actual reverse-Z coefficients. Compare depth with the
    # reversed and zero-baseline alternatives to catch swapped/uniform eyes.
    left,right=depths
    errors=[[],[],[]]
    shifts=[]
    for y in range(0,h,5):
        for x in range(0,w,5):
            k=y*w+x
            z=left[k]
            distance=b/max(.00000001,z+a)
            if not .3<distance<2.4:
                continue
            dx=round(.064*w*.5*fx/distance)
            if dx<=0 or x-dx<0 or x+dx>=w:
                continue
            shifts.append(dx)
            for dest,j in zip(errors,(k-dx,k,k+dx)):
                dest.append(min(1,abs(z-right[j])/z))
    assert len(shifts)>1000
    correct,same,reversed_=map(statistics.mean,errors)
    assert correct < min(same,reversed_)*.65,(correct,same,reversed_)
    diff=sum(abs(u-v) for u,v in zip(colors[0][::4],colors[1][::4]))/(w*h)
    assert diff>1
    result=dict(compositorViews=int(frames[0][2]),simTracked=True,presented=75,
                frozenTick=488,resumedTick=int(by_frame[70][1]),instrumentPage=int(by_frame[59][-1]),
                syntheticPair=dict(baselineMM=64,resolution=[w,h],tick=488,redMeanDifference=round(diff,4),
                matchedSamples=len(shifts),nearMedianShiftPixels=statistics.median(shifts),
                relativeDepthError=dict(projected=round(correct,6),unshifted=round(same,6),swapped=round(reversed_,6))))
    (out/'stereo.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)


def check(udid, app, out, gallery):
    def run(*args):
        return subprocess.check_output(["xcrun","simctl",*map(str,args)],timeout=100,text=True).strip()
    run('install',udid,app)
    data=Path(run('get_app_container',udid,BUNDLE,'data'))/'Documents'
    out.mkdir(parents=True,exist_ok=True)
    def launch(*flags, marker='present 0 '):
        token=str(secrets.randbits(31))
        log=data/f'immersive-{token}.log'
        run('launch','--terminate-running-process',udid,BUNDLE,'--trace',token,'--seek',488,*flags)
        deadline=time.monotonic()+55
        while marker:
            text=log.read_text() if log.exists() else ''
            if marker in text:
                break
            if time.monotonic()>deadline or 'fatal' in text or 'open-error' in text:
                raise RuntimeError(f"ImmersiveSpace failed to reach {marker}\n{text[-900:]}")
            time.sleep(.125)
        return token
    def capture(i):
        time.sleep(1.9 if i else 3.1)
        run('io',udid,'screenshot','--type=png',out/f'{NAMES[i]}.png')
    try:
        token=launch('--enter','--vr-test',marker='ended frames 75')
        audit(data,token,out)
        for f in data.glob(f'test-{token}-*'):
            f.unlink()
        if gallery:
            # Verify the actual reopened selection window after flying.
            capture(0)
            for pose in range(4):
                launch('--enter','--freeze','--pose',pose)
                capture(pose+1)
    finally:
        subprocess.run(['xcrun','simctl','terminate',udid,BUNDLE],check=False)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('output',type=Path)
    ap.add_argument('--app',type=Path)
    ap.add_argument('--gallery',action='store_true')
    args=ap.parse_args()
    app=args.app or Path(subprocess.check_output([Path(__file__).with_name("build-flight.sh"),"vision-sim"],
                         text=True).strip().splitlines()[-1])
    check(os.environ["VISION_SIM"],app.resolve(),args.output,args.gallery)
