from common import *
from verify_run import release
def acceptance():
 cert,proof=release(221)
 frozen=D/'reviews/R2/F1'
 parent=load(frozen/'intake.json')
 require(sha(frozen/'input.sha256')==parent['manifest'] and parent['manifest'].startswith('d5eb7ebd2b49170'),'wrong reference')
 src=frozen/'input/F1'
 proofsrc=D/'packages'/cert['tag']/'proof/src/graphics/src/apple/bench219'
 table=[]
 for mode,name in [('off','A'),('split','FS'),('on','F')]:
  for lib in ('hardware','daylight','clear_dusk','nocturnal','night'):
   f=src/mode/(lib+'.metal')
   h=sha(f)
   require(h in (frozen/'input.sha256').read_text(),'not in manifest')
   expect=proof['libs']['A1'][lib]if name=='A' else proof['libs']['bench219'][name+'/'+lib]['sha256']
   require(h==expect,'not shipped: '+str(f))
   if name!='A':require(sha(proofsrc/name/f.name)==h,'stale source')
   table.append(dict(mode=mode,arm=name,library=lib,sha256=h,source=str(f),build=cert['build'],version=cert['version'],package=cert['attest'],owner='F1',edition='R2'))
 return table
if __name__=='__main__':
 data=acceptance()
 dest=D/'reviews/measure/assist-221.csv'
 output(dest,data)
 print(len(data),'libraries',sha(dest))
