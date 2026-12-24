"""Read matched probes as JSONL. Diagnose first unequal stage, never certify coverage."""
import json
import re
import sys

KEY = 'id weather vis lib quality view tick pose x y sample'.split()
STAGES = 'input coverage coord deriv light k2 omega plane travel theta trig packet flow noise slope normal ray gate query rawhit chosen return optical foam surface fog rgba'.split()

def read(path):
    out = {}
    with open(path) as fp:
        for n, line in enumerate(fp, 1):
            row = json.loads(line)
            key = tuple(row[k] for k in KEY)
            stages = row['stages']
            if key in out or set(stages) != set(STAGES):
                raise ValueError((path, n, 'duplicate probe or missing/unknown stage'))
            for stage, words in stages.items():
                if not isinstance(words, list) or any(not re.fullmatch('[0-9a-f]{8}', w) for w in words):
                    raise ValueError((path, n, stage, 'expected raw 32-bit hex words'))
                if not words and stage in ('input', 'coverage', 'rgba'):
                    raise ValueError((path, n, stage, 'required stage'))
            out[key] = stages
    if not out:
        raise ValueError('empty probe set')
    return out

def locate(a, b):
    for key in sorted(set(a) | set(b)):
        record = dict(zip(KEY, key))
        if key not in a or key not in b:
            yield dict(record, missing='left' if key not in a else 'right')
            continue
        for stage in STAGES:
            u, v = a[key][stage], b[key][stage]
            if u != v:
                yield dict(record, stage=stage, left=u, right=v, rgba_diff=a[key]['rgba']!=b[key]['rgba'])
                break

if __name__ == '__main__':
    a, b = map(read, sys.argv[1:])
    count = 0
    for row in locate(a, b):
        print(json.dumps(row))
        count += 1
    print('left', len(a), 'right', len(b), 'unequal or missing', count, file=sys.stderr)
    sys.exit(int(count != 0))
