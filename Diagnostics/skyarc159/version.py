from pathlib import Path
import sys
o,n,fromVer,toVer=sys.argv[1:]
for name,token in [('platform/Apple/SkyArc.xcodeproj/project.pbxproj','[sdk=iphone*]" = NUM;'),('platform/Apple/build-flight.sh',"CFBundleVersion='NUM'"),('graphics/Info.plist','<key>CFBundleVersion</key><string>NUM</string>')]:
 p=Path(name);s=p.read_text();assert token.replace('NUM',o) in s and fromVer in s
 p.write_text(s.replace(token.replace('NUM',o),token.replace('NUM',n)).replace(fromVer,toVer))
if fromVer!=toVer:
 for path in ['graphics/Cargo.toml','Cargo.lock']:
  p=Path(path);s=p.read_text();assert s.count('"'+fromVer+'"')==1
  p.write_text(s.replace('"'+fromVer+'"','"'+toVer+'"'))
