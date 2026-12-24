"""Explicit A versus omitted selector on 221, stage-only; excludes promotion or FPS."""
from flight import batch
from stage219pairs import analysis
from common import *
def run():
 cases=[]
 for p,order in ((1,'ABBA'),(0,'BAAB')):
  for letter in order:
   cases.append(dict(mode='nora-stages',period=p,q=1,arm='A',blind=(letter=='B')))
 batch(221,'isolation',cases)
def check():
 dst=D/'frames/b221/images/isolation'
 files=sorted(dst.glob('*/run.json'))
 require(len(files)==8,'expected eight')
 for d,letter in zip(files,'ABBABAAB'):
  v=load(d)
  require((letter=='B')==v['blind']==('--experiment219' not in v['args']) and not any('meter' in x for x in v['args']),'not off')
  require('Duo meter' not in (d.parent/'launch.log').read_text(),'meter still present')
  require(load(d.parent/'data/nora219.json')['lab']['actual']=='A','wrong selection')
 print('No meter launch; sealed A for all eight. A explicit, B omitted.')
if __name__=='__main__':
 if sys.argv[1]=='run':run()
 check()
