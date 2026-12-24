from pathlib import Path
import sys,re
build=sys.argv[1]
for f in ['graphics/Cargo.toml','Cargo.lock','graphics/Info.plist','platform/Apple/build-flight.sh','platform/Apple/SkyArc.xcodeproj/project.pbxproj']:
 path=Path(f)
 t=path.read_text()
 if f=='Cargo.lock':
  t=t.replace('name = "sky-arc"\nversion = "0.10.9"', 'name = "sky-arc"\nversion = "0.10.10"')
 else:
  t=t.replace('0.10.9','0.10.10')
 t=re.sub(r'(?<=CFBundleVersion</key><string>)15\d',build,t)
 t=re.sub(r"(?<=CFBundleVersion=')15\d",build,t)
 t=re.sub(r'(?<="CURRENT_PROJECT_VERSION\[sdk=iphone\*\]" = )15\d',build,t)
 path.write_text(t)
