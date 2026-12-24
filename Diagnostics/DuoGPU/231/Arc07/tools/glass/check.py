import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'fc'))
from check import D,L,check,emit
arms={'F':D/'work/labglass/graphics/src/apple/bench219/F/daylight.metal',**{k:D/f'jobs/A2/fix/out/daylight-{k}.metal'for k in ['COPY','HLP']}}
exp=[[list(arms)[ord(c)-65]for c in row]for row in ['ABC','BCA','CAB','ACB','BAC','CBA']]
for i,row in enumerate(exp):
 for arm in row:
  msg=(L/('gl3'+chr(97+i)+'-'+arm.lower())/'EXPERIMENT.txt').read_text()
  expected=('GLASS'if arm!='F'else 'F')+'/'+arm
  assert 'route '+expected+';' in msg
emit(D/'analysis'/sys.argv[1],check('gl3','f698ee0ad74e0c9fac9af10ac2d24e98af0cb239bf3654a7f70269bed1583515',L/'hlp-lock.sha256',arms,exp,tag='hlp_facade_fs'))
