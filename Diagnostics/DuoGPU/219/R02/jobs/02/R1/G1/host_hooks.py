"""Optional I2 owner handoff. Pure text transforms only, no launch or device access."""


def one(src, key, new):
    if src.count(key) != 1:
        raise ValueError(f'GP forwarding drift: {key[:70]}')
    return src.replace(key,new)


def forward(nora_source, flight_source):
    """Input and output: I2-patched duo-nora.py and duo-flight.py, in that order."""
    if '--gp219-east-window' in nora_source or '--gp219-east-window' in flight_source:
        raise ValueError('GP forwarding already installed')
    parse='    opts=parser.parse_args()'
    nora_source=one(nora_source,parse,"""    parser.add_argument('--gp219-east-window',action='store_true')
    opts=parser.parse_args()
    if opts.gp219_east_window and (opts.arm!='GP' or opts.mode!='nora-photos'
                                  or opts.offline or opts.recover_run):
        parser.error('GP east window requires a fresh nora-photos GP run')
    if opts.arm=='GP' and opts.mode!='nora-photos' and not opts.offline:
        parser.error('GP only supports nora-photos')""")
    arm="        args += ['--experiment219', opts.arm]"
    flight_source=one(flight_source,arm,arm+"""
        if getattr(opts,'gp219_east_window',False):
            if opts.arm!='GP' or opts.mode!='nora-photos':
                raise ValueError('GP window only supports nora-photos')
            args.append('--gp219-east-window')""")
    parse='    opts = ap.parse_args()'
    flight_source=one(flight_source,parse,"""    ap.add_argument('--experiment219',dest='arm',choices=('GP',),default=argparse.SUPPRESS)
    opts = ap.parse_args()
    if hasattr(opts,'arm') and (opts.mode!='photos' or opts.offline or opts.mist_test
            or opts.photo_weather or opts.full_mirror):
        ap.error('GP only supports fresh clear survey photos')""")
    return nora_source,flight_source
