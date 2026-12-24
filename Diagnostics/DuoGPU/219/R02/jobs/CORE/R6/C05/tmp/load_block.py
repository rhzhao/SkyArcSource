def load(path):
    pub, dyn, order = [], {}, []
    def finite(c):
        raise ValueError(f'non-finite {c}')
    for n, line in enumerate(Path(path).read_text(errors='replace').splitlines(), 1):
        for tag, sink in (('PUB219 {', 'pub'), ('DYN219 {', 'dyn')):
            i = line.find(tag)
            if i < 0:
                continue
            try:
                ev = json.loads(line[i + len(tag) - 1:], parse_constant=finite)
            except (json.JSONDecodeError, ValueError) as e:
                raise ValueError(f'{path}:{n}: malformed {tag[:6]} line ({e})')
            if not isinstance(ev, dict):
                raise ValueError(f'{path}:{n}: {tag[:6]} line is not an object')
            if sink == 'pub':
                pub.append(ev)
            elif 'src' not in ev and 'event' in ev:
                order.append(ev['event'])
                dyn[ev['event']] = ev
    if order != ['plan', 'k06', 'sites', 'stream', 'shells', 'views', 'verdict']:
        raise ValueError(f'{path}: DYN219 events {order}: not exactly one complete launch')
    mode = dyn['plan'].get('mode')
    if mode not in SITES:
        raise ValueError(f'{path}: unknown mode {mode!r}')
    # PUB219 launch binding and seal shape (seal hash itself: C01 compare222).
    if not pub:
        raise LookupError(f'{path}: no PUB219 lines (publication not recorded)')
    kinds = [e.get('kind') for e in pub]
    seqs = [e.get('seq') for e in pub]
    if kinds[0] != 'start' or kinds[-1] != 'end' or kinds.count('start') != 1 or kinds.count('end') != 1:
        raise ValueError(f'{path}: PUB219 not one start..end launch')
    if seqs != list(range(len(pub))):
        raise ValueError(f'{path}: PUB219 seq not 0..{len(pub) - 1} strictly increasing (truncated or spliced)')
    end = pub[-1]
    if end.get('lines') != len(pub) - 1 or end.get('content') != kinds.count('content'):
        raise ValueError(f'{path}: PUB219 end counts {end.get("lines")}/{end.get("content")} != {len(pub) - 1}/{kinds.count("content")}')
    bad = [e.get('seq') for e in pub if e.get('edit') != mode or e.get('build') != 222]
    if bad:
        raise ValueError(f'{path}: PUB219 lines {bad[:5]} not edit={mode} build=222')
    sums = {}
    for e in pub:
        if e.get('kind') != 'content' or 'regions' not in e:
            continue
        ch = e.get('ch')
        name = e.get('name', '')
        if ch == 'blas':
            if not name.startswith('class/'):
                continue
            key = (ch, name.split('/')[1])
        else:
            key = (ch, None)
        acc = sums.setdefault(key, {})
        for r, v in e['regions'].items():
            cnt = v.get('n') if isinstance(v, dict) else None
            if not isinstance(cnt, int) or isinstance(cnt, bool) or cnt < 0:
                raise ValueError(f'{path}: PUB219 seq {e.get("seq")} region {r} count {cnt!r}')
            acc[r] = acc.get(r, 0) + cnt
    for ch in ('main', 'mirror', 'shadow'):
        regs = sums.get((ch, None))
        if not regs or any(r not in regs for r in ('old', 'near', 'far', 'rest')):
            raise LookupError(f'{path}: {ch} content with old/near/far/rest regions missing')
    return mode, sums, dyn


