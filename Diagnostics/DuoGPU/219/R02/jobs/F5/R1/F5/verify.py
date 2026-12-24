"""Run from the F5 job directory with python3 -B verify.py. No Metal or device."""
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import tempfile

import patch

HERE = Path(__file__).resolve().parent
BASE = patch.D / 'baseline/A1'


def check(pred, msg):
    if not pred:
        raise AssertionError(msg)


def reject(src, mode):
    try:
        patch.transform(src, mode)
    except ValueError:
        return
    raise AssertionError('unexpected acceptance: ' + mode)


def verify_library(src, out, mode):
    # Remove only the three helper insertions and restore the original branch bodies.
    # All remaining source bytes (including every other material and entry) must match.
    restored = patch._replace(out, '// duo219 F5 R1 ' + mode + '\n', '')
    for owner, name, gate in patch.BRANCHES:
        helper = patch._function(out, name)
        raw = patch._function(src, owner)
        body = patch._branch(raw, gate)
        locals_ = patch.LOCALS if name == 'f5_lake' else ''
        if mode == 'split':
            check(helper.split(') {\n', 1)[1] == locals_ + body + '}', 'split body ' + name)
        args = ', '.join(p.split()[-1] for p in patch._params(helper))
        call = '        return ' + name + '(' + args + ');\n'
        check(patch._branch(patch._function(out, owner), gate) == call, 'caller ' + name)
        restored = patch._replace(restored, helper + '\n\n', '')
        restored = patch._replace(restored, call, body)
        if locals_:
            restored = patch._replace(restored, '    metal::float3 c_23 = {};\n',
                                     '    metal::float3 c_23 = {};\n' + locals_)
    if mode == 'on':
        restored = patch._replace(restored, patch._function(out, 'f5_lake_wash') + '\n\n', '')
        restored = patch._replace(restored, patch._function(out, 'water_radiance'),
                                  patch._function(src, 'water_radiance'))
    check(restored == src, 'unrelated source changed')
    for token in ['tracer.intersect(', 'opaque.intersect(', 'intersection_query<triangle_data>',
                  'accept_any_intersection(true)', 'forced_opacity::non_opaque',
                  'commit_triangle_intersection(', 'metal::fwidth(', 'metal::dfdx(', 'metal::dfdy(',
                  'metal::reflect(', 'scene_ray(', 'city_ray(', 'water_radiance(']:
        check(out.count(token) == src.count(token), 'count changed: ' + token)
    for expr in ['scene_ray(p_21 +', 'city_ray(p_59 +', '(p_20.y + 0.26)']:
        tail = src[src.index(expr):].splitlines()[0]
        check(out.count(tail) == 1, 'ray guard or arguments changed: ' + expr)
    check(out[out.index('struct sea_vsInput {'):]==src[src.index('struct sea_vsInput {'):],
          'sea entries changed')
    for retry in ('split','on'):
        reject(out, retry)


def run_cpu(ref, hand):
    def fn(src, name):
        m = re.search(r'^(?:metal::float[234]|float) ' + name + r'\(\n.*?^\}', src, re.M | re.S)
        check(m, 'CPU missing ' + name)
        return m[0]

    # Keep the reference operations and source order. Map vector constructors and
    # address spaces to clang's CPU vector extension. MSL decimal literals are float.
    shared = ['packet','rotate','sat','gradient','water_light','wash_phase','shore_wash']
    funcs = ['water_radiance', 'f5_river', 'f5_night', 'f5_lake']
    code = '\n'.join(fn(ref, n) for n in shared)
    for ns, src, names in [('ref',ref,funcs),('hand',hand,['f5_lake_wash']+funcs)]:
        code += '\nnamespace ' + ns + ' {\n' + '\n'.join(fn(src, n) for n in names) + '\n}\n'
    code = re.sub(r'metal::float([234])\(', r'metal::make\1(', code)
    code = re.sub(r'\b(\d+\.\d+)\b', r'\1f', code)
    code = code.replace('constant ', 'const ').replace('device ', '')
    tmp = Path(tempfile.mkdtemp(prefix='cpu-', dir=HERE/'tmp'))
    unit = tmp/'unit.cpp'
    unit.write_text((HERE/'cpu.cpp').read_text().replace('// @MSL',code))
    env = dict(os.environ, TMPDIR=str(tmp), CLANG_MODULE_CACHE_PATH=str(tmp/'modules'))
    subprocess.run(['/usr/bin/clang++','-std=c++17','-fno-modules','-O0','-ffp-contract=off',
                    str(unit),'-o',str(tmp/'unit')], env=env, check=True)
    subprocess.run([str(tmp/'unit')],env=env,check=True)


def main():
    expected = {}
    for line in (BASE.parent/'A1.sha256').read_text().splitlines():
        digest, filename = line.split()
        expected[filename] = digest
    check(sha256((BASE.parent/'A1.sha256').read_bytes()).hexdigest() ==
          '03bae8975977705f2733b3905c15c12b44a88b91e0c97c430f0a58137c984513', 'manifest')
    arms = {}
    for filename, digest in expected.items():
        data = (BASE/filename).read_bytes()
        check(sha256(data).hexdigest()==digest, 'wrong source ' + filename)
        src = data.decode()
        check(patch.transform(src,'off')==src, 'off')
        reject(src,'other')
        reject(src+'\n','split')
        reject(src+'\n','on')
        if digest in patch.EXCLUDED:
            check(all(patch.transform(src,m)==src for m in ('split','on')), 'excluded')
            print(filename, 'all modes unchanged')
            continue
        for mode in ('split','on'):
            out = patch.transform(src,mode)
            verify_library(src,out,mode)
            check(out==patch.transform(src,mode), 'nondeterministic')
            if mode=='on':
                check(patch.transform(src)==out,'default')
            names = ['water_radiance','shore_wash','f5_river','f5_lake','f5_night']
            if mode=='on':
                names.append('f5_lake_wash')
            if mode not in arms:
                arms[mode]=out
            for name in names:
                check(patch._function(out,name)==patch._function(arms[mode],name), 'library drift '+name)
            print(filename,mode,sha256(out.encode()).hexdigest())
    check(len(expected)==7, 'library count')
    print('PASS: A1 identity/round trip, off, repeated and wrong inputs, guards, calls, sea, other bytes.',flush=True)
    run_cpu(arms['split'],arms['on'])


if __name__ == '__main__':
    main()
