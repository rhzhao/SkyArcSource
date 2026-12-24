import numpy as np
from PIL import Image
S='/Volumes/SkyArcStorage/Diagnostics/Metal217/survey/A-A-2-photo-'
L=lambda p: np.asarray(Image.open(S+p).convert('RGBA')).astype(np.int16)
def n(a,b):
    m=np.abs(a-b).max(-1); return int((m>0).sum()), int(m.max())
for i in ['03','05','13','25']: print(i,'off.repeatAA vs 64.A', n(L(f'hilloff/repeatAA/{i}.png'),L(f'hill64/A/{i}.png')), 'off.repeatAA vs on.A', n(L(f'hilloff/repeatAA/{i}.png'),L(f'hillon/A/{i}.png')))
for i in ['24','32']: print(i,'64.repeatAA vs off.A', n(L(f'hill64/repeatAA/{i}.png'),L(f'hilloff/A/{i}.png')))
print('05 on.repeatAA vs 64.repeat-equiv(off.repeatAA)', n(L('hillon/repeatAA/05.png'),L('hilloff/repeatAA/05.png')))
print('05 on.repeatAA vs 64.A', n(L('hillon/repeatAA/05.png'),L('hill64/A/05.png')))
