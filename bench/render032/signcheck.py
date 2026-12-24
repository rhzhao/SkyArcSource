from common import *
def profiles():
 h=host();dirs=[Path.home()/p for p in ['Library/MobileDevice/Provisioning Profiles','Library/Developer/Xcode/UserData/Provisioning Profiles']]
 template=h['APP']
 if not template.exists():template=h['OUTPUT'].with_name('Duo-'+digest(os.fsencode(Path.home()/'Documents/Me Projects/SkyArcEngine'))[:12])/template.relative_to(h['OUTPUT'])
 profile=template/'embedded.mobileprovision'
 def meta(f):return plistlib.loads(subprocess.check_output(['security','cms','-D','-i',f],stderr=subprocess.DEVNULL))
 old=meta(profile)
 print('Original exists',template.is_dir(),'logical',template!=h['APP'],'expires UTC',old['ExpirationDate'],'now',datetime.datetime.utcnow(),'has development',old['Entitlements'].get('get-task-allow'))
 print('Authorized signing environments',[(d.name,d.is_dir())for d in dirs])
 for d in dirs:
  for p in d.glob('*.mobileprovision'):
   try:m=meta(p)
   except Exception:continue
   if m['Entitlements'].get('application-identifier')==old['Entitlements'].get('application-identifier') and m['TeamIdentifier']==old['TeamIdentifier'] and m['Entitlements'].get('get-task-allow'):
    print('Same app',m['ExpirationDate'],'same cert set',m['DeveloperCertificates']==old['DeveloperCertificates'],'included old devices',set(old.get('ProvisionedDevices',[])).issubset(m.get('ProvisionedDevices',[])))
if __name__=='__main__':profiles()
