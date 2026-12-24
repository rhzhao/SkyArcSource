"""QX03 · light static self-check (no compiler, no GPU). Usage: python3 -I -B selfcheck.py

Checks: Q03 prefix of probe.metal, bracket balance, kernel names, shared
constants, CSV headers kept, original perf encode blocks kept verbatim, and a
CPU model of the orders: q03_enqueue (SIMD-ballot stable rank) == qx_audit
expected slot, Ac compaction == A' order, plus exact negative-control counts.
Prints one line per check; exit 1 on any failure.
"""
from pathlib import Path
import random
import re
import sys

K = Path(__file__).resolve().parent
metal = (K / 'probe.metal').read_text()
rs = (K / 'probe.rs').read_text()
q03m = (K.parent / 'Q03' / 'probe.metal').read_text()
q03r = (K.parent / 'Q03' / 'probe.rs').read_text()
bad = []


def check(name, ok, info=''):
    print(('ok   ' if ok else 'FAIL ') + name + (f'  {info}' if info else ''))
    if not ok:
        bad.append(name)


def strip(code, rust):
    out, i, n = [], 0, len(code)
    while i < n:
        c = code[i]
        if code.startswith('//', i):
            j = code.find('\n', i)
            i = n if j < 0 else j
        elif code.startswith('/*', i):
            i = code.index('*/', i) + 2
        elif c == '"':
            i += 1
            while code[i] != '"':
                i += 2 if code[i] == '\\' else 1
            i += 1
            out.append('""')
        elif c == "'" and rust:
            if code[i + 1] == '\\':
                i = code.index("'", i + 2) + 1
            elif i + 2 < n and code[i + 2] == "'":
                i += 3
            elif code[i + 1] not in "'" and i + 2 < n and ord(code[i + 1]) > 127 and code[i + 2] == "'":
                i += 3
            else:
                i += 1  # lifetime
        else:
            out.append(c)
            i += 1
    return ''.join(out)


def balanced(code):
    st, pairs = [], {')': '(', ']': '[', '}': '{'}
    for c in code:
        if c in '([{':
            st.append(c)
        elif c in pairs:
            if not st or st.pop() != pairs[c]:
                return False
    return not st


check('probe.metal starts with K/Q03/probe.metal byte for byte', metal.startswith(q03m))
check('probe.metal brackets balanced', balanced(strip(metal, False)))
check('probe.rs brackets balanced', balanced(strip(rs, True)))

kernels = set(re.findall(r'kernel\s+void\s+(\w+)\s*\(', metal))
used = set(re.findall(r'pso\("(\w+)"', rs))
check('every pso() kernel is defined', used <= kernels, f'used={sorted(used)} missing={sorted(used - kernels)}')
check('every kernel is used', kernels <= used, f'unused={sorted(kernels - used)}')

defs = dict((k, int(v)) for k, v in re.findall(r'#define\s+(\w+)\s+(\d+)u', metal))
consts = dict((k, int(v)) for k, v in re.findall(r'const\s+(\w+):\s*usize\s*=\s*(\d+);', rs))
pairs = [(k, k) for k in consts if k.startswith(('S_', 'QC_', 'QA_'))]
mism = [(k, consts[k], defs.get(k)) for k, _ in pairs if defs.get(k) != consts[k]]
check('S_/QC_/QA_ slot constants match', not mism and len(pairs) >= 36, f'n={len(pairs)} mismatch={mism}')
check('USES/BATCH/SIDE match', defs['Q03_USES'] == consts['USES'] and defs['Q03_BATCH'] == int(re.search(r'const BATCH: u32 = (\d+)', rs)[1])
      and defs['Q03_SIDE'] == int(re.search(r'const SIDE: u32 = (\d+)', rs)[1]))
check('FLAG_SENTINEL matches', defs['QX_FLAG_SENTINEL'] == int(re.search(r'const FLAG_SENTINEL: u32 = (\d+)', rs)[1]))
check('QC/QA slots fit', defs['QC_USE'] + 9 <= defs['QC_SLOT'] and defs['QA_SIG'] < defs['QA_SLOT'])
fields = re.search(r'struct Q03Params \{(.*?)\};', metal, re.S)[1]
check('Q03Params has 12 x 4 bytes', len(re.findall(r';', fields)) == 12)

for head in ['frame,encode,mode,arm,variant,phase,start_tick,end_tick,ticks,ns_per_tick,ms,status',
             'frame,encode,mode,variant,cap,tol,inject,valid,ref_hits,written,lost,dup,spurious,oob,']:
    check(f'CSV header kept: {head[:40]}...', head in rs and head in q03r)


def block(code, start):
    i = code.index(start)
    depth, j = 0, code.index('{', i)
    for k in range(j, len(code)):
        depth += code[k] == '{'
        depth -= code[k] == '}'
        if depth == 0:
            return code[i:k + 1]


for start in ['Variant::Empty => {', 'Variant::Direct => {\n                    let Some(p) = &self.pipes.direct', 'Variant::Queue(k) => {\n                    let (Some(pe)']:
    check(f'Q03 encode block kept verbatim: {start.splitlines()[0]}', block(rs, start) == block(q03r, start))
check('Q03 stamp / clear prologue kept', block(rs, 'if need_stamps || mode.verify {') == block(q03r, 'if need_stamps || mode.verify {'))
check('Q03 timing loop kept', block(rs, 'for l in &labels {') == block(q03r, 'for l in &labels {'))
check('side passes never call begin()', 'self.begin(' not in rs[rs.index('// ---- untimed side passes'):rs.index('fn report(&mut self')])

# ---------------------------------------------------------------- CPU order model
W = 32


def enqueue_order(keys, valid):
    """q03_enqueue: per-simdgroup ballot rounds, prefix over simdgroups, prefix over keys."""
    K = max(keys) + 1 if keys else 1
    cnt = [[0] * K for _ in range(8)]
    rank = [0] * 256
    for sg in range(8):
        lanes = range(sg * W, sg * W + W)
        pending = {l for l in lanes if valid[l]}
        while pending:
            first = min(pending) - sg * W
            lk = keys[sg * W + first]
            mine = [l for l in lanes if l in pending and keys[l] == lk]
            for l in mine:
                rank[l] = sum(1 for m in mine if m < l)
            cnt[sg][lk] = len(mine)
            pending -= set(mine)
    total = [0] * K
    for k in range(K):
        s = 0
        for g in range(8):
            c = cnt[g][k]
            cnt[g][k] = s
            s += c
        total[k] = s
    base, acc = [0] * K, 0
    for k in range(K):
        base[k] = acc
        acc += total[k]
    return {l: base[keys[l]] + cnt[l // W][keys[l]] + rank[l] for l in range(256) if valid[l]}


def audit_slot(keys, valid, l):
    return sum(1 for j in range(256) if valid[j] and (keys[j] < keys[l] or (keys[j] == keys[l] and j < l)))


def ac_order(valid, T):
    pos, n = {}, 0
    for c in range(0, 256, T):
        G = T // W
        cnts = [sum(valid[c + g * W + x] for x in range(W)) for g in range(G)]
        for lid in range(T):
            j = c + lid
            if valid[j]:
                sg, lane = lid // W, lid % W
                rank = sum(valid[c + sg * W + x] for x in range(lane))
                pos[j] = n + sum(cnts[:sg]) + rank
        n += sum(cnts)
    return pos


rng = random.Random(3)
ok_enq = ok_ac = True
for trial in range(300):
    dens = rng.choice([0.0, 0.05, 0.5, 0.9, 1.0])
    valid = [rng.random() < dens for _ in range(256)]
    for km, nk in ((0, 1), (1, 9), (2, 144)):
        keys = [rng.randrange(nk) if km else 0 for _ in range(256)]
        if km == 2 and trial % 3 == 0:
            keys = [rng.randrange(3) * 16 + rng.randrange(2) for _ in range(256)]
        e = enqueue_order(keys, valid)
        a = {l: audit_slot(keys, valid, l) for l in range(256) if valid[l]}
        ok_enq &= e == a and sorted(e.values()) == list(range(sum(valid)))
    orig = {l: sum(valid[:l]) for l in range(256) if valid[l]}
    for T in (32, 64, 128, 256):
        ok_ac &= ac_order(valid, T) == orig
check('CPU model: q03_enqueue order == qx_audit expected slot (A\', B, C keys)', ok_enq)
check('CPU model: qx_ac compaction order == A\' original order (T=32..256)', ok_ac)

# negative controls: swap -> exactly 2 bad slots per batch with >= 2 entries
valid = [True] * 256
keys = [l % 9 for l in range(256)]
e = enqueue_order(keys, valid)
slots = {v: l for l, v in e.items()}
slots[0], slots[1] = slots[1], slots[0]
badslot = sum(1 for l in range(256) if slots[audit_slot(keys, valid, l)] != l)
check('CPU model: swap negative control gives exactly 2 bad slots per batch', badslot == 2)

# grammar sanity: every mode tag used by plan.sh must be a \w+ tag
plan = (K / 'plan.sh').read_text() if (K / 'plan.sh').exists() else ''
tags = re.findall(r'\bq_(\w+)', plan)
check('plan.sh modes are \\w+ tags', all(re.fullmatch(r'\w+', t) for t in tags), f'{len(tags)} tags')

print('FAILED' if bad else 'ALL OK', len(bad))
sys.exit(1 if bad else 0)
