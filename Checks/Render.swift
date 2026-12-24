import Foundation
import Metal
import CoreGraphics
import ImageIO
import UniformTypeIdentifiers

// Offscreen regression tests. No snapshots, CPU waits or texture readbacks
// are enabled in the game. This executable shares its real frame encoder.
@main
struct RenderTest {
    static func main() throws {
        guard let device = MTLCreateSystemDefaultDevice() else { fatalError("Metal is required") }
        let capture = CommandLine.arguments.contains("--capture")
        let small = CommandLine.arguments.contains("--economy")
        let w = capture ? 1920 : 1280, h = w*9/16
        let controls = Session()
        controls.select(.explore)
        controls.toggle()
        var now = 100.0
        func advance(_ count:Int) -> Snapshot {
            var v = controls.hud
            for _ in 0..<count {
                now += 1.0/60
                v = controls.frame(now)
            }
            return v
        }
        controls.press(126)
        precondition(advance(30).pose.pitch < 0)
        controls.keys.remove(126)
        controls.press(125)
        precondition(advance(30).pose.pitch > 0)
        controls.keys.remove(125)
        controls.stick.y = -0.7
        precondition(advance(27).pose.pitch < 0)
        controls.stick.y = 0.7
        precondition(advance(27).pose.pitch > 0)
        controls.stick = .zero
        controls.press(13)
        _ = advance(28)
        controls.keys.remove(13)
        let held = controls.thrustPercent
        controls.toggle()
        controls.toggle()
        _ = advance(22)
        precondition(held > 60 && held < 95 && controls.thrustPercent == held)
        controls.press(1)
        _ = advance(15)
        controls.keys.remove(1)
        precondition(controls.thrustPercent < held)
        controls.press(27)
        precondition(controls.thrustPercent == 0)
        controls.press(24)
        precondition(controls.thrustPercent == 100)
        controls.press(38)
        precondition(advance(80).gear == 1)
        controls.press(32)
        precondition(advance(80).gear == 0)
        controls.press(0)
        precondition(controls.hud.gearMode == GearAuto)
        controls.reset()
        precondition(controls.thrustPercent == 50)
        print("PASS: keyboard and stick pitch, throttle hold and limits, pause and gear controls")
        let game = Session()
        game.conditions.cycling = false
        let source = URL(fileURLWithPath:"App/Scene.msl")
        let profile = RenderProfile(device,economy:small)
        let renderer = try Renderer(device:device,game:game,shaderURL:source,profile:profile)
        let output = MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.bgra8Unorm,width:w,height:h,mipmapped:false)
        output.storageMode = .shared
        output.usage = .renderTarget
        let target = device.makeTexture(descriptor:output)!
        let count = w*h
        print(device.name, w,h,"samples:",profile.samples,"cloud steps:",profile.steps)
        func frame(_ renderer:Renderer,_ state:Snapshot,features:UInt32=7) -> Double {
            let cmd = renderer.queue.makeCommandBuffer()!
            precondition(renderer.encode(state,to:target,buffer:cmd,features:features))
            cmd.commit()
            cmd.waitUntilCompleted()
            precondition(cmd.status == .completed,"Render failed: \(String(describing:cmd.error))")
            return (cmd.gpuEndTime-cmd.gpuStartTime)*1000
        }
        func pixels(_ state:Snapshot,_ features:UInt32=7,_ engine:Renderer?=nil) -> [UInt32] {
            _ = frame(engine ?? renderer,state,features:features)
            var colors = [UInt32](repeating:0,count:count)
            colors.withUnsafeMutableBytes {
                target.getBytes($0.baseAddress!,bytesPerRow:w*4,from:MTLRegionMake2D(0,0,w,h),mipmapLevel:0)
            }
            precondition(colors.allSatisfy { $0>>24 == 255 } && colors.min()! != colors.max()!)
            return colors
        }
        func changed(_ label:String,_ a:[UInt32],_ b:[UInt32],minimum:Int) {
            var diffs = 0
            for i in 0..<count {
                let da = Int(a[i]&255)-Int(b[i]&255)
                let db = Int((a[i]>>8)&255)-Int((b[i]>>8)&255)
                let dc = Int((a[i]>>16)&255)-Int((b[i]>>16)&255)
                if max(abs(da),abs(db),abs(dc))>=3 { diffs += 1 }
            }
            print(label,diffs,"changed pixels")
            precondition(diffs>=minimum,"\(label) effect absent, got \(diffs)")
        }
        func save(_ image:[UInt32],_ name:String) {
            guard capture else { return }
            let url = URL(fileURLWithPath:".build/\(name).png")
            let bitmap = CGBitmapInfo(rawValue:CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue)
            let provider = CGDataProvider(data:image.withUnsafeBytes { Data($0) } as CFData)!
            let img = CGImage(width:w,height:h,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:w*4,
                              space:CGColorSpace(name:CGColorSpace.sRGB)!,bitmapInfo:bitmap,provider:provider,
                              decode:nil,shouldInterpolate:false,intent:.defaultIntent)!
            let dst = CGImageDestinationCreateWithURL(url as CFURL,UTType.png.identifier as CFString,1,nil)!
            CGImageDestinationAddImage(dst,img,nil)
            precondition(CGImageDestinationFinalize(dst))
        }
        game.inspecting = true
        game.orbit = V3(2.21,0.112,24)
        game.conditions.hour = 9.5
        var state = game.hud
        let hero = pixels(state)
        let l = renderer.lighting
        let sky = renderer.targets.sky!
        print("shadow map sizes",l.local.width,l.close.width,l.distant.width,"sky",sky.width,sky.height)
        print("allocated bytes for shadows, relief, density, sky",
              l.local.allocatedSize+l.close.allocatedSize+l.distant.allocatedSize,l.relief.allocatedSize,
              l.density.allocatedSize,sky.allocatedSize)
        changed("Aircraft shadow",hero,pixels(state,6),minimum:500)
        if profile.samples>1 {
            let single = try Renderer(device:device,game:game,shaderURL:source,
                                      profile:RenderProfile(device,economy:small,antialias:false))
            changed("MSAA",hero,pixels(state,7,single),minimum:1000)
        }
        game.select(.explore)
        game.inspecting = true
        game.conditions.hour = 17.52
        game.conditions.weather = .clear
        game.orbit = V3(-0.31,0.102,24)
        state = game.hud
        state.pose = regionPose(1)
        state.pose.y = 2880
        let skyFrame = pixels(state)
        changed("Volume",skyFrame,pixels(state,5),minimum:5000)
        // Moving within the layer with a fixed clock still changes the cloud volume.
        game.conditions.weather = .cloud
        state.pose.y = 2520
        let inside = pixels(state)
        changed("In cloud layer",inside,pixels(state,5),minimum:10000)
        state.seconds = 30
        changed("Wind",inside,pixels(state),minimum:1000)
        game.conditions.weather = .clear
        game.conditions.hour = 8.1
        game.orbit = V3(-0.76,0.49,25)
        state.pose = regionPose(3)
        state.pose.y = 883
        let rock = pixels(state)
        changed("Terrain detail",rock,pixels(state,3),minimum:3000)
        // Keep aircraft out of the frame to isolate offscreen landscape casters.
        game.inspecting = false
        game.cockpit = true
        state.pose.pitch = -0.26
        changed("World shadows",pixels(state),pixels(state,6),minimum:1000)
        state.pose = Pose(x:44,y:115,z:-1900,bank:0,pitch:-0.37,heading:0.42,speed:100)
        let apron = pixels(state)
        changed("Airport shadows",apron,pixels(state,6),minimum:300)
        game.conditions.weather = .rain
        game.conditions.hour = 23
        _ = pixels(state)
        game.conditions.hour = 10
        game.conditions.weather = .clear
        game.cockpit = false
        state.seconds = 9
        game.conditions.hour = 8.25
        state.pose = Pose(x:738,y:185,z:-1260,bank:-0.24,pitch:-0.095,heading:0.38,speed:151)
        let port = pixels(state)
        save(port,"01-City")
        changed("City buildings",port,pixels(state,7|8),minimum:20000)
        game.conditions.hour = 9.8
        state.pose = regionPose(5)
        state.pose.y = groundHeight(state.pose.x,state.pose.z)+82
        state.pose.pitch = -0.017
        state.pose.bank = 0.17
        let canopy = pixels(state)
        save(canopy,"02-Forest")
        changed("Tree crowns",canopy,pixels(state,7|16),minimum:4000)
        state.pose = Pose(x:-7630,y:1150,z:10600,bank:-0.30,pitch:-0.082,heading:0.185,speed:150)
        state.pose.y = groundHeight(state.pose.x,state.pose.z)+312
        game.conditions.hour = 9.25
        let ridge = pixels(state)
        save(ridge,"03-Ridge")
        changed("8 m mountain mesh",ridge,pixels(state,7|32),minimum:4000)
        game.conditions.weather = .fog
        game.conditions.hour = 7.4
        state.pose = Pose(x:650,y:160,z:-1330,bank:0.28,pitch:-0.11,heading:0.56,speed:130)
        let mist = pixels(state)
        save(mist,"04-Mist")
        game.conditions.weather = .clear
        changed("Visibility",mist,pixels(state),minimum:30000)
        state.pose = regionPose(4)
        game.conditions.hour = 22
        _ = pixels(state)
        game.conditions.hour = 10
        func timeFlight(_ label:String, _ pose:Pose,_ weather:SkyWeather) {
            game.conditions.weather = weather
            state.pose = pose
            var ms = [Double]()
            for j in 0...65 {
                autoreleasepool {
                    state.seconds = Float(j)/60
                    state.pose.x += sin(pose.heading)*2.5
                    state.pose.z += cos(pose.heading)*2.5
                    let time = frame(renderer,state)
                    if j>=6 { ms.append(time) }
                }
            }
            ms.sort()
            print(label, String(format:"60 GPU frames, median %.3f ms, p95 %.3f ms",ms[29],ms[56]))
        }
        var portRun = regionPose(4)
        portRun.z += 850
        portRun.x += 120
        portRun.y -= 40
        timeFlight("City",portRun,.clear)
        timeFlight("City fog",portRun,.fog)
        timeFlight("Forest",regionPose(5),.clear)
        timeFlight("Forest fog",regionPose(5),.fog)
        timeFlight("Ridge",Pose(x:-7280,y:1550,z:11200,bank:0,pitch:-0.14,heading:-0.64,speed:150),.clear)
        print("PASS: rendered pixels, MSAA selection, light maps, clouds, terrain, rain and night")
    }
}
