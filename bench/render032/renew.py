"""Renew the existing development profile via the project's Xcode signing configuration. No install."""
from common import *
with exclusive():
 dev,u=confirm(218)
 info=host()
 team=info['signing_team']()
 folder=info['OUTPUT']
 assert folder.resolve().is_relative_to(Path('/Volumes/SkyArcStorage/Library')) and not info['APP'].exists()
 folder.mkdir(mode=0o700,exist_ok=True,parents=True)
 log=folder/('provision-'+stamp()+'.log')
 with log.open('xb') as f:
  status=subprocess.run(['xcodebuild','-project',AP/'SkyArc.xcodeproj','-scheme','SkyArc','-configuration','Release','-destination','id='+u,'-derivedDataPath',folder/'xcode','-allowProvisioningUpdates','DEVELOPMENT_TEAM='+team,'CODE_SIGN_STYLE=Automatic','COMPILER_INDEX_STORE_ENABLE=NO','build'],cwd=S,stdout=f,stderr=subprocess.STDOUT,timeout=900).returncode
 txt=log.read_text(errors='replace').replace(team,'[team]').replace(dev,'[dev]').replace(u,'[device]')
 msgs=[re.sub(r'[\w.+-]+@[\w.-]+','[user]',x) for x in txt.splitlines() if 'error:' in x.lower() or 'failed with' in x.lower()]
 print('Xcode preparation status',status,'errors',len(msgs),flush=True)
 for x in msgs[:4]:print(x[:350])
 if not status:
  validate_signing(u);a=info['APP']
  m=plistlib.loads(subprocess.check_output(['security','cms','-D','-i',a/'embedded.mobileprovision']))
  doc=dict(at=now(),type='Development template only',profile_expires=m['ExpirationDate'].isoformat()+'Z',valid=True,installed=False)
  put(SCOPE/'provision-renewal.json',doc);print(doc)
 sys.exit(status)
