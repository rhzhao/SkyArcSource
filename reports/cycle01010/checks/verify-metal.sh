#!/bin/bash
# macOS arm64, native MetalFX. No simulator or phone is used.
set -eu
cd "$(dirname "$0")/../../.."
. ./tools/rust-env.sh
cargo build --offline --locked --release -p sky-arc --lib
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
src=platform/Apple/FlightLab
# Redirect trace output to the test directory, away from real app logs.
sed 's/static let shared = MapTrace()/static let shared = MapTrace(folder: URL(fileURLWithPath: CommandLine.arguments[1]))/' "$src/MapTrace.swift" > "$d/MapTrace.swift"
grep -q 'MapTrace(folder:' "$d/MapTrace.swift"
# Exercise the shipping Apple map presenter with a non-visible native layer.
sed '/^  private final class MapHost:/,$d' "$src/Atlas.swift" > "$d/AtlasProbe.swift"
cat >> "$d/AtlasProbe.swift" <<'SWIFT'
@main struct MapMatrix {
 static func main() {
   let e=Engine()
   let viewport=CGSize(width:1024,height:640)
   let screen=CGSize(width:1536,height:960)
   e.layer.frame=CGRect(origin:.zero,size:viewport)
   e.layer.drawableSize=viewport
   e.layer.maximumDrawableCount=3
   e.queue.async {
    let lease=MapLease()
    var cam=Camera()
    cam.y=558; cam.yaw=2; cam.pitch = -19
    var count=0
    var firstDepth: Float?
    for period in [1,2,3,0] {
      for (light,drag) in [(false,false),(true,false),(true,true),(true,false),(false,true),(false,false)] {
        autoreleasepool {
          var pick:[Float]=[0.5,0.5,0.0]
          let status=e.render(Selection(period:period),light,cam,1.0,drag,viewport,screen,&pick,lease)
          guard status==1, pick[2]>0 else { fatalError("status \(status), pick \(pick)") }
          if let firstDepth { precondition(abs(firstDepth - pick[2]) < 0.05) } else { firstDepth = pick[2] }
          var settled=false
          for _ in 0..<600 {
            let pending=e.pendingTerrain(cam,pump:true)
            if pending==0 {settled=true;break}
            if pending>3 { fatalError("unexpected pending \(pending)") }
            Thread.sleep(forTimeInterval:0.008)
          }
          let direct=light && drag
          print("period=\(period) economy=\(light) preview=\(drag) \(e.fxState) \(e.layer.drawableSize) depth=\(pick[2]) settled=\(settled)")
          fflush(stdout)
          precondition(settled && e.layer.drawableSize==(direct ? viewport : screen))
          precondition(e.fxState == (direct ? "直出":"MetalFX"))
          count += 1
        }
      }
    }
    e.reset()
    print("\(count) frames OK")
    exit(0)
   }
   dispatchMain()
 }
}
#endif
SWIFT
xcrun --sdk macosx swiftc -sdk "$(xcrun --sdk macosx --show-sdk-path)" -parse-as-library -target arm64-apple-macos13.0 -O -import-objc-header "$src/Game.h" "$src/FlightFX.swift" "$src/MapNotes.swift" "$d/MapTrace.swift" "$d/AtlasProbe.swift" "$CARGO_TARGET_DIR/release/libsky_arc.a" -framework ApplicationServices -framework CoreVideo -framework Carbon -framework Metal -framework QuartzCore -liconv -Xlinker -dead_strip -o "$d/probe-metal"
"$d/probe-metal" "$d/trace"
