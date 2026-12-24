import SwiftUI

/// North-up chart, shared by the free-flight selector and the pause screen.
struct Atlas: View {
    let pose: Pose
    let selectable: Bool
    let selected: Int
    let choose: (Int) -> Void
    let close: () -> Void

    @StateObject private var relief = ReliefRaster()
    private let mapAspect = CGFloat(WorldHalfX * 2) / CGFloat(WorldMaxZ - WorldMinZ)
    private let names = ["雾湾机场", "雪岭", "翡翠群岛", "赤岩峡谷"]
    private let lime = Color(red:0.82, green:1, blue:0.37)
    private let dark = Color(red:0.024, green:0.078, blue:0.13)

    var body: some View {
        GeometryReader { proxy in
            let s = proxy.size
            let inset = min(s.height * 0.05, 34)
            let gap = min(s.width * 0.035, 42)
            let edge = max(1, min(820, min(s.height-2*inset, (s.width-gap-2*inset)*0.47/mapAspect)))
            let width = min(420, s.width-edge*mapAspect-gap-2*inset)
            HStack(spacing:gap) {
                chart(edge)
                VStack(alignment:.leading,spacing:edge < 350 ? 5 : 10) {
                    HStack {
                        Label("区域地图",systemImage:"map.fill")
                            .font(.system(size:edge < 420 ? 19 : 25,weight:.bold))
                        Spacer()
                        Button(action:close) {
                            Image(systemName:"xmark")
                                .font(.system(size:15,weight:.bold))
                                .frame(width:44,height:44)
                                .background(.white.opacity(0.11),in:Circle())
                        }.accessibilityLabel("关闭地图")
                    }
                    HStack(spacing:6) {
                        Image(systemName:selectable ? "airplane" : "location.north.fill")
                        Text(selectable ? "选择自由飞行起点" : "当前位置 · 距各起点")
                        Spacer(minLength:0)
                        if width > 280 { Text("21.6 × 30.4 km").monospacedDigit() }
                    }.font(.system(size:edge < 360 ? 12 : 14,weight:.medium))
                        .foregroundStyle(lime)
                    ForEach(names.indices,id:\.self) { i in
                        row(i,edge:edge)
                    }
                    if edge >= 320 {
                        HStack {
                            Image(systemName:"location.north.fill").foregroundStyle(.cyan)
                                .rotationEffect(.radians(Double(pose.heading)))
                            Text("航向 " + String(format:"%03d°",heading))
                            Spacer()
                            Text("海拔 " + String(Int(pose.y.rounded())) + " m")
                        }.font(.system(size:edge < 420 ? 12 : 14,weight:.medium))
                            .monospacedDigit().foregroundStyle(.white.opacity(0.85))
                            .padding(.top,4)
                    }
                }
                .frame(width:max(1,width),height:min(edge,560))
            }
            .frame(width:s.width,height:s.height)
        }
        .foregroundStyle(.white)
        .buttonStyle(.plain)
        .background {
            LinearGradient(colors:[Color(red:0.045,green:0.17,blue:0.24),dark,dark.opacity(0.97)],
                           startPoint:.topLeading,endPoint:.bottomTrailing).ignoresSafeArea()
        }
        .task {
            // One shared task keeps the expensive terrain sampling off the UI thread.
            relief.image = await ReliefRaster.shared.value
        }
    }

    private var heading: Int { (Int((pose.heading*180 / .pi).rounded()) % 360 + 360) % 360 }

    private func row(_ i: Int, edge: CGFloat) -> some View {
        let origin = regionPose(Int32(i))
        let dist = hypot(pose.x-origin.x,pose.z-origin.z)
        let on = selectable && selected == i
        let large = edge > 415
        return Button { choose(i) } label: {
            HStack(spacing:large ? 14 : 9) {
                Text("0\(i+1)")
                    .font(.system(size:large ? 15 : 12,weight:.bold,design:.monospaced))
                    .frame(width:large ? 36 : 28,height:large ? 36 : 28)
                    .foregroundStyle(on ? dark : .white)
                    .background(on ? lime : .white.opacity(0.12),in:Circle())
                VStack(alignment:.leading,spacing:4) {
                    Text(names[i]).font(.system(size:large ? 18 : 14,weight:.semibold))
                    if large {
                        Text("起点海拔 \(Int(origin.y)) m")
                            .font(.system(size:13)).foregroundStyle(.white.opacity(0.68))
                    }
                }
                Spacer(minLength:2)
                if selectable {
                    Image(systemName:"arrow.up.right")
                        .font(.system(size:large ? 16 : 13,weight:.bold))
                        .foregroundStyle(on ? lime : .white.opacity(0.65))
                } else {
                    Text(String(format:"%.1f km",dist/1000))
                        .font(.system(size:large ? 15 : 12,weight:.medium,design:.monospaced))
                }
            }
            .padding(.horizontal,large ? 16 : 10)
            .frame(maxWidth:.infinity,maxHeight:.infinity)
            .background(on ? lime.opacity(0.105) : .white.opacity(0.055),
                        in:RoundedRectangle(cornerRadius:12))
            .overlay(RoundedRectangle(cornerRadius:12)
                .stroke(on ? lime : .white.opacity(0.15),lineWidth:on ? 1.4 : 1))
            .contentShape(Rectangle())
        }
        .disabled(!selectable)
        .accessibilityAddTraits(on ? .isSelected : [])
    }

    private func location(_ p: Pose, _ side: CGFloat) -> CGPoint {
        let scale = side / CGFloat(WorldMaxZ - WorldMinZ)
        return CGPoint(x:side*mapAspect/2 + CGFloat(p.x)*scale,y:(CGFloat(WorldMaxZ)-CGFloat(p.z))*scale)
    }

    private func chart(_ edge: CGFloat) -> some View {
        let large = edge > 415
        let width = edge*mapAspect
        let here = location(pose,edge)
        return ZStack {
            if let relief = relief.image {
                Image(decorative:relief,scale:1).resizable().interpolation(.high)
            } else {
                dark
                ProgressView().tint(.white)
            }
            Canvas { ctx,size in
                var grid = Path()
                for i in 1..<8 {
                    let q = size.height*CGFloat(i)/8
                    grid.move(to:CGPoint(x:q,y:0))
                    grid.addLine(to:CGPoint(x:q,y:size.height))
                    grid.move(to:CGPoint(x:0,y:q))
                    grid.addLine(to:CGPoint(x:size.width,y:q))
                }
                ctx.stroke(grid,with:.color(.white.opacity(0.18)),lineWidth:0.75)
                var bar = Path()
                let x = CGFloat(15), y = size.height-16
                bar.move(to:CGPoint(x:x,y:y-4))
                bar.addLine(to:CGPoint(x:x,y:y))
                bar.addLine(to:CGPoint(x:x+edge/8,y:y))
                bar.addLine(to:CGPoint(x:x+edge/8,y:y-4))
                ctx.stroke(bar,with:.color(.white),lineWidth:2)
                // Place the pin away from the aircraft when both share the same coordinate.
                for i in names.indices {
                    let point = location(regionPose(Int32(i)),edge)
                    var leader = Path()
                    leader.move(to:point)
                    leader.addLine(to:labelPoint(point,here:here,large:large,width:width))
                    ctx.stroke(leader,with:.color(dark),lineWidth:3)
                    ctx.stroke(leader,with:.color(.white),lineWidth:1.5)
                    ctx.fill(Path(ellipseIn:CGRect(x:point.x-3,y:point.y-3,width:6,height:6)),with:.color(.white))
                }
            }
            VStack(alignment:.leading,spacing:1) {
                Text("N").font(.system(size:12,weight:.heavy))
                Image(systemName:"location.north.fill").font(.system(size:14))
            }.padding(8).background(dark.opacity(0.76),in:Capsule())
                .position(x:25,y:31)
            Text("3.8 km").font(.system(size:11,weight:.bold,design:.monospaced))
                .shadow(color:.black,radius:2)
                .position(x:15+edge/16,y:edge-30)
            ForEach(names.indices,id:\.self) { i in
                let mark = location(regionPose(Int32(i)),edge)
                let on = selectable && selected == i
                Button { choose(i) } label: {
                    Text("0\(i+1)")
                        .font(.system(size:large ? 14 : 12,weight:.bold,design:.monospaced))
                        .foregroundStyle(on ? dark : .white)
                        .frame(width:large ? 33 : 26,height:large ? 33 : 26)
                        .background(on ? lime : dark,in:Circle())
                        .overlay(Circle().stroke(on ? lime : .white,lineWidth:1.5))
                        .shadow(color:.black.opacity(0.5),radius:3,y:2)
                        .frame(width:44,height:44)
                        .contentShape(Rectangle())
                }
                .disabled(!selectable)
                .accessibilityLabel(names[i])
                .position(labelPoint(mark,here:here,large:large,width:width))
            }
            Image(systemName:"location.north.fill")
                .font(.system(size:large ? 19 : 14,weight:.bold))
                .rotationEffect(.radians(Double(pose.heading)))
                .foregroundStyle(.cyan)
                .frame(width:large ? 32 : 24,height:large ? 32 : 24)
                .background(dark,in:Circle()).overlay(Circle().stroke(.cyan,lineWidth:1.5))
                .position(x:min(width-15,max(15,here.x)),y:min(edge-15,max(15,here.y)))
                .allowsHitTesting(false)
                .accessibilityLabel("当前位置")
        }.frame(width:width,height:edge)
            .clipShape(RoundedRectangle(cornerRadius:16))
            .overlay(RoundedRectangle(cornerRadius:16).stroke(.white.opacity(0.22)))
    }

    private func labelPoint(_ point: CGPoint, here: CGPoint, large: Bool, width: CGFloat) -> CGPoint {
        let dx: CGFloat = here.x < point.x ? 1 : -1
        let diff: CGFloat = large ? 41 : 31
        let side = point.x < 20 + diff ? 1 : point.x > width-20-diff ? -1 : dx
        return CGPoint(x:point.x+side*diff,y:point.y-(large ? 16 : 10))
    }
}

private final class ReliefRaster: ObservableObject {
    @Published var image: CGImage?
    static let shared = Task.detached(priority:.userInitiated) { rasterize() }

    static func rasterize() -> CGImage? {
        let width = 324, height = 456
        let half = Float(WorldHalfX)
        let spacing = half*2 / Float(width)
        let stride = width+2
        var heights = [Float](repeating:0,count:stride*(height+2))
        for row in 0..<(height+2) {
            let z = Float(WorldMaxZ)-(Float(row)-0.5)*spacing
            for col in 0..<stride {
                heights[row*stride+col] = groundHeight((Float(col)-0.5)*spacing-half,z)
            }
        }

        typealias RGB = SIMD3<Float>
        func clamp(_ t: Float) -> Float { min(1,max(0,t)) }
        func mix(_ a: RGB,_ b: RGB,_ t: Float) -> RGB { a+(b-a)*clamp(t) }
        var pixels = [UInt8](repeating:255,count:width*height*4)
        for row in 0..<height {
            let z = Float(WorldMaxZ)-(Float(row)+0.5)*spacing
            for col in 0..<width {
                let x = (Float(col)+0.5)*spacing-half
                let i = (row+1)*stride+col+1
                let h = heights[i]
                let west = heights[i-1], east = heights[i+1]
                let north = heights[i-stride], south = heights[i+stride]
                var color: RGB
                if h <= 0 {
                    let coast = max(west,east,north,south) > 0
                    let ripple = 0.47 + 0.23*sin(x*0.00067+z*0.00045)+0.23*cos(z*0.00034)
                    color = coast ? RGB(69,161,180) : mix(RGB(9,40,72),RGB(21,86,115),ripple)
                } else {
                    color = mix(RGB(81,152,116),RGB(61,98,93),h/840)
                    let red = clamp((x-2000)/2800)*clamp((z-3000)/4500)
                    color = mix(color,mix(RGB(198,133,76),RGB(125,68,51),h/1050),red)
                    let snow = clamp((-x-2000)/2800)*clamp((z-3000)/4500)
                    color = mix(color,RGB(216,234,239),clamp((h-850)/440)*snow)
                    color = mix(color,RGB(235,221,175),1-h/65)
                    let slope = (east-west+south-north)/(2*spacing)
                    let shade = max(0.52,min(1.33,0.97+slope*0.46))
                    let contour: Float = h.truncatingRemainder(dividingBy:200)<15 ? 0.88 : 1
                    color *= shade*contour
                }
                let p = (row*width+col)*4
                for j in 0..<3 { pixels[p+j] = UInt8(clamping:Int(color[j])) }
            }
        }
        guard let source = CGDataProvider(data:Data(pixels) as CFData) else { return nil }
        return CGImage(width:width,height:height,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:width*4,
                       space:CGColorSpaceCreateDeviceRGB(),
                       bitmapInfo:CGBitmapInfo(rawValue:CGImageAlphaInfo.premultipliedLast.rawValue),
                       provider:source,decode:nil,shouldInterpolate:true,intent:.defaultIntent)
    }
}
