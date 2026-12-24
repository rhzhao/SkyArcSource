from phone import *
p=argparse.ArgumentParser()
p.add_argument('build',type=int);p.add_argument('mode')
p.add_argument('label');p.add_argument('--recover',action='store_true');p.add_argument('--period',type=int,default=1)
a=p.parse_args();meter(a.build,a.mode,a.label,a.recover,a.period)
