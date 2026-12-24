"""Optional I2 handoff. Pure text only; no writes, launch or device access."""
def one(src,anchor,replacement):
    if src.count(anchor)!=1:
        raise ValueError('I2 argument forwarding anchor drift')
    return src.replace(anchor,replacement)


def forward(nora_source, flight_source):
    """I2 owner may apply to its *already transformed* strings in a diagnostic clone."""
    if '--v3-proof' in nora_source or '--v3-proof' in flight_source:
        raise ValueError('V3 already forwarded')
    parse='    opts=parser.parse_args()'
    nora_source=one(nora_source, parse, """    parser.add_argument('--v3-proof',action='store_true')
    parser.add_argument('--v3-hiz',action='store_true')
    opts=parser.parse_args()
    if (opts.v3_proof or opts.v3_hiz) and (
            not opts.v3_proof or opts.mode!='nora-stages' or opts.arm!='VO' or
            opts.recover_run or opts.offline):
        parser.error('V3 requires nora-stages VO --v3-proof and a fresh run')""")
    select="        args += ['--experiment219', opts.arm]"
    flight_source=one(flight_source,select,select+"""
        if getattr(opts,'v3_proof',False):
            if opts.mode!='nora-stages' or opts.arm!='VO':
                raise ValueError('V3 only supports VO stages')
            args.append('--v3-proof')
            if getattr(opts,'v3_hiz',False):
                args.append('--v3-hiz')""")
    return nora_source,flight_source


def after_flush(flight):
    """Optional text handoff to the collector. Do not copy on I2's earlier marker."""
    if 'V219 closed valid=' in flight:
        raise ValueError('duplicate close barrier')
    # Keep the owning collector's existing console read, deadline, early error
    # handling and interruption collection. Nothing is launched by this file.
    marker=r"""                if any(re.fullmatch(r'Duo done rows=\d+ interrupted=false', s) for s in lines):
                    break"""
    change=r"""                needs_ledger = (opts.mode in ('nora-stages','nora-photos')
                                and getattr(opts,'arm','') in ('VS','VO'))
                done = any(re.fullmatch(r'Duo done rows=\d+ interrupted=false', s) for s in lines)
                if done and (not needs_ledger or 'V219 closed valid=true' in lines):
                    break
                if done and needs_ledger and 'V219 closed valid=false' in lines:
                    raise RuntimeError(f'V219 rejected the proof. See {log}')"""
    guard='                if any(s.startswith(stop) for s in lines):'
    return one(one(flight,marker,change),guard,
        '                if any(s.startswith(stop) and not (needs_ledger and done and s.startswith("Duo done ")) for s in lines):')
