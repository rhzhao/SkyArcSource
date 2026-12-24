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
