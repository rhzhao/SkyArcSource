import json,subprocess,sys,plistlib
from pathlib import Path
D=Path(__file__).resolve().parents[1];p=D/'uitest'/'Touch.xcodeproj';p.mkdir(exist_ok=True)
q=Path('/Volumes/SkyArcStorage/Workspace/SkyArcEngine/platform/Apple/SkyArc.xcodeproj')
d=json.loads(subprocess.check_output(['plutil','-convert','json','-o','-',q/'project.pbxproj']))
id=lambda s: d['rootObject'][:-2]+s
o=d['objects']={k:r for k,r in d['objects'].items() if k[-2:] in '01 02 04 06 07 09 13 15 23 33 34 40 41 44 45'.split()}
o[id('01')].update(targets=[id('06')],attributes={'LastUpgradeCheck':'1600'})
o[id('02')].update(children=[id('13'),id('04')])
o[id('04')].update(children=[id('15')])
o[id('06')].update(dependencies=[])
o[id('13')]={'isa':'PBXFileReference','lastKnownFileType':'sourcecode.c.objc','path':'Touch.m','sourceTree':'<group>'}
o[id('23')]={'isa':'PBXBuildFile','fileRef':id('13')}
o[id('33')].update(files=[id('23')])
o[id('34')].update(files=[])
for s in ['40','41']:
 o[id(s)].update(buildSettings={'SDKROOT':'iphoneos','SUPPORTED_PLATFORMS':'iphonesimulator','IPHONEOS_DEPLOYMENT_TARGET':'17.0','TARGETED_DEVICE_FAMILY':'1','CLANG_ENABLE_MODULES':'YES','CLANG_ENABLE_OBJC_ARC':'YES','ONLY_ACTIVE_ARCH':'YES'})
for s in ['44','45']:
 o[id(s)].update(buildSettings={'GENERATE_INFOPLIST_FILE':'YES','PRODUCT_BUNDLE_IDENTIFIER':'org.skyarc.debug235.uitests','PRODUCT_NAME':'$(TARGET_NAME)','TEST_TARGET_APPLICATION_IDENTIFIER':'org.skyarc.flightlab.apple','LD_RUNPATH_SEARCH_PATHS':'$(inherited) @executable_path/Frameworks @loader_path/Frameworks'})
(p/'project.pbxproj').write_bytes(plistlib.dumps(d))
ref=f'<BuildableReference BuildableIdentifier="primary" BlueprintIdentifier="{id("06")}" BuildableName="FlightUITests.xctest" BlueprintName="FlightUITests" ReferencedContainer="container:Touch.xcodeproj"/>'
schemes=p/'xcshareddata'/'xcschemes';schemes.mkdir(parents=True,exist_ok=True)
(schemes/'Flight.xcscheme').write_text(f'''<?xml version="1.0" encoding="UTF-8"?>
<Scheme LastUpgradeVersion="1600" version="1.7">
 <BuildAction parallelizeBuildables="NO" buildImplicitDependencies="NO">
 <BuildActionEntries><BuildActionEntry buildForTesting="YES" buildForRunning="NO" buildForProfiling="NO" buildForArchiving="NO" buildForAnalyzing="NO">{ref}</BuildActionEntry></BuildActionEntries></BuildAction>
 <TestAction buildConfiguration="Debug" selectedDebuggerIdentifier="" selectedLauncherIdentifier="Xcode.IDEFoundation.Launcher.PosixSpawn" shouldUseLaunchSchemeArgsEnv="NO">
 <Testables><TestableReference skipped="NO" parallelizable="NO">{ref}</TestableReference></Testables></TestAction></Scheme>''')
