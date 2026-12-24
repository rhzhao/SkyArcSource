"""Optional pure-text I2 handoff. No startup, launch, device, or filesystem access."""
import ast


def one(src, key, new):
    if src.count(key) != 1:
        raise ValueError(f'GP forwarding drift: {key[:70]}')
    return src.replace(key,new)


def arm_option(src):
    """Reuse an existing --experiment219, including multiline and named choices."""
    calls = [n for n in ast.walk(ast.parse(src)) if isinstance(n,ast.Call)
             and isinstance(n.func,ast.Attribute) and n.func.attr=='add_argument'
             and any(isinstance(a,ast.Constant) and a.value=='--experiment219' for a in n.args)]
    if len(calls)>1:
        raise ValueError('duplicate I2 --experiment219')
    if not calls:
        # Same choices as I2. Reject GP outside photos without fencing off the other arms.
        return src, ("    ap.add_argument('--experiment219',dest='arm',"
                     "choices=('A','VS','VO','V','G','GS','FS','F','F2','GP'),"
                     "default=argparse.SUPPRESS)\n"), ''
    call = calls[0]
    kwargs = {k.arg:k.value for k in call.keywords}
    dest = ast.literal_eval(kwargs['dest']) if 'dest' in kwargs else 'experiment219'
    if dest not in ('arm','experiment219'):
        raise ValueError('unknown I2 experiment destination')
    if 'choices' in kwargs:
        old = ast.get_source_segment(src,call)
        choices = ast.get_source_segment(src,kwargs['choices'])
        value = "tuple(dict.fromkeys((*("+choices+"),'GP')))"
        src = one(src,old,one(old,choices,value))
    alias = '' if dest=='arm' else """    if getattr(opts,'experiment219',None) is not None:
        opts.arm=opts.experiment219
"""
    return src,'',alias


def forward(nora_source, flight_source):
    """Inputs and outputs are duo-nora.py and duo-flight.py after I2, in that order."""
    for arg in ('--gp219-east-window','--gp219-plane'):
        if arg in nora_source or arg in flight_source:
            raise ValueError('GP forwarding already installed')
    nora_source=one(nora_source,'    opts=parser.parse_args()',"""    parser.add_argument('--gp219-east-window',action='store_true')
    parser.add_argument('--gp219-plane',choices=('A-E','G-E','A-C','G-C'))
    opts=parser.parse_args()
    if (opts.gp219_east_window or opts.gp219_plane) and (
            opts.arm!='GP' or opts.mode!='nora-photos' or opts.offline or opts.recover_run):
        parser.error('GP options require a fresh nora-photos GP run')
    if opts.arm=='GP' and opts.mode!='nora-photos' and not opts.offline:
        parser.error('GP only supports nora-photos')""")
    flight_source,option,alias=arm_option(flight_source)
    arm="        args += ['--experiment219', opts.arm]"
    flight_source=one(flight_source,arm,arm+"""
        if getattr(opts,'gp219_east_window',False):
            if opts.arm!='GP' or opts.mode!='nora-photos':
                raise ValueError('GP window only supports nora-photos')
            args.append('--gp219-east-window')
        if getattr(opts,'gp219_plane',None):
            if opts.arm!='GP' or opts.mode not in ('nora-photos','photos'):
                raise ValueError('GP planes only support photos')
            args += ['--gp219-plane',opts.gp219_plane]""")
    parse='    opts = ap.parse_args()'
    # Baseline fixed captures are q1. Only touch the q1-only parser while it
    # remains present. Never override a newer I2 owner's quality validation.
    if "any(r[k] != '1' for k in ('quality', 'rt', 'fx'))" in flight_source:
        option += "    ap.add_argument('--quality',type=int,choices=(1,2),default=1)\n"
        flight_source=one(flight_source,'weather=0, *, first=None):','weather=0, *, first=None, quality=1):')
        flight_source=one(flight_source,"any(r[k] != '1' for k in ('quality', 'rt', 'fx'))",
                          "(r['quality'],r['rt'],r['fx']) != (str(quality),'1',str(int(quality==1)))")
        flight_source=one(flight_source,'weather, first=rows[0])','weather, first=rows[0],quality=quality)')
        for path in ('opts.offline',"output / 'data'"):
            begin=f'validate({path}, opts.mode, ids, opts.mist_test, opts.full_mirror, opts.photo_weather'
            flight_source=one(flight_source,begin+')',begin+',quality=opts.quality)')
        alias += """    if opts.quality==2 and opts.mode!='photos':
        ap.error('Native fixed capture requires photos')
"""
    flight_source=one(flight_source,parse,option+"""    ap.add_argument('--gp219-plane',choices=('A-E','G-E','A-C','G-C'))
    opts = ap.parse_args()
"""+alias+"""    if opts.gp219_plane and getattr(opts,'arm',None)!='GP':
        ap.error('GP plane requires GP')
    if getattr(opts,'arm',None)=='GP' and (opts.mode!='photos' or opts.offline or opts.mist_test
            or opts.photo_weather or opts.full_mirror):
        ap.error('GP only supports fresh clear survey photos')""")
    # I2's Nora driver and the fixed-shot driver share this command builder.
    # Keep the actual app selectors (never any host/device arguments) in the
    # already-created run record for M5's independent GP audit.
    launch="    log = output / 'launch.log'"
    flight_source=one(flight_source,launch,"""    if getattr(opts,'arm',None)=='GP':
        runfile=output/'run.json'
        record_meta=json.loads(runfile.read_text())
        if record_meta['run']!=run or record_meta['mode']!=opts.mode:
            raise ValueError('GP launch identity mismatch')
        expected_period=opts.period
        if expected_period is None:
            periods={(int(key)-1)//14 for key in record_meta['ids']}
            expected_period=next(iter(periods)) if len(periods)==1 else None
        record_meta.update(arm='GP',quality=opts.quality,period=expected_period,
                           args=args[args.index('--')+1:])
        runfile.write_text(json.dumps(record_meta,indent=2))
"""+launch)
    if "    if hasattr(opts,'arm'):\n"+arm in flight_source:
        flight_source=one(flight_source,"    if hasattr(opts,'arm'):\n"+arm,
                          "    if getattr(opts,'arm',None):\n"+arm)
    return nora_source,flight_source
