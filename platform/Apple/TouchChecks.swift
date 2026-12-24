// Build on the Mac with FlightLab/TouchControls.swift.
import Foundation
import CoreGraphics

@main struct TouchChecks {
  static func main() {
    for d: CGFloat in [98, 112, 148, 178] {
      let half = d / 2
      let center = CGPoint(x: half, y: half)
      for anchor in [CGPoint.zero, CGPoint(x: 171,y: 193), CGPoint(x: 375,y: 8)] {
        precondition(TouchResponse.stick(anchor, from: anchor, diameter: d) == .zero)
        let moved = CGPoint(x: anchor.x + d * 0.4, y: anchor.y)
        let roll = TouchResponse.stick(moved, from: anchor, diameter: d)
        precondition(roll.width > 0.999 && roll.height == 0)
      }
      let core = CGPoint(x: half + 1, y: half - 1)
      precondition(TouchResponse.stick(core, from: center, diameter: d) == .zero)
      for a in 0..<72 {
        let theta = CGFloat(a) * CGFloat.pi / 36
        var last: CGFloat = 0
        for i in 0...60 {
          let r = CGFloat(i) * d / 100
          let u = TouchResponse.stick(
            CGPoint(x: half + r * cos(theta), y: half + r * sin(theta)), from: center, diameter: d)
          let gain = hypot(u.width, u.height)
          precondition(gain <= 1.0001 && gain + 0.0001 >= last)
          last = gain
        }
        precondition(last > 0.999)
      }
      precondition(TouchResponse.stick(CGPoint(x: half, y: d), from: center, diameter: d).height > 0.99)
      precondition(TouchResponse.yaw(half, width: d) == 0)
      precondition(TouchResponse.yaw(0, width: d) == -1 && TouchResponse.yaw(d, width: d) == 1)
      precondition(TouchResponse.power(d / 6 + 3, height: d) == 1)
      precondition(
        TouchResponse.power(0, height: d) == 1.2 && TouchResponse.power(d, height: d) == 0)
    }

    // Mirror UIKit's simultaneous per-view contacts and arbitrary release order.
    var stick = FingerTrack<Int>()
    var lever = FingerTrack<Int>()
    var camera = FingerTrack<Int>()
    precondition(stick.begin(201, at: .zero))
    precondition(lever.begin(202, at: .zero))
    precondition(camera.begin(203, at: .zero))
    precondition(!stick.begin(204, at: .zero))
    precondition(lever.move(202, to: CGPoint(x: 0, y: -18))?.height == -18)
    precondition(stick.move(201, to: CGPoint(x: 31, y: 28))?.width == 31)
    precondition(camera.move(203, to: CGPoint(x: 1, y: 1)) != nil && !camera.dragged)
    precondition(camera.move(203, to: CGPoint(x: 18, y: 0)) != nil && camera.dragged)
    precondition(!lever.finish(201) && stick.finish(201) && stick.owner == nil)
    precondition(lever.move(202, to: CGPoint(x: 0, y: 1))?.height == 19)
    precondition(lever.finish(202) && camera.finish(203))
    precondition(stick.begin(211, at: .zero) && !stick.dragged)

    for large in [true, false] {
      let size = CGSize(width: 678, height: 432)
      let cold = TouchLayout(size, large: large, safeLeft: 84)
      precondition(cold.leading >= 84 && cold.padLeft < 84 && cold.compact)
      let right = TouchLayout(size, large: large, safeRight: 84)
      precondition(right.padRight >= 84 && right.trailing >= 84)
      let cam = CGRect(x: 6, y: 0, width: 76, height: 91)
      let outer = TouchLayout(CGSize(width: 678, height: 431), obstructions: [cam], large: large)
      precondition(outer.leading > cam.maxX && outer.padLeft < cam.maxX)
      let flipped = TouchLayout(
        CGSize(width: 678, height: 431), obstructions: [cam.offsetBy(dx: 590, dy: 333)],
        large: large)
      precondition(flipped.padRight >= 678 - 596)
      let area = CGSize(width: 951, height: 634)
      for split in [
        CGRect(x: 446, y: 0, width: 59, height: 634), CGRect(x: 0, y: 290, width: 951, height: 52),
      ] {
        let layout = TouchLayout(area, fold: split, large: large)
        let low = area.height - layout.bottom
        for left in [true,false] {
          let stick = layout.stickZone(left: left)
          let height = layout.throttle + 54 + (layout.stackPower ? 160.0 : (layout.gearBeside ? 56.0 : 108.0))
          let width = max(130, layout.pads)
          let power = CGRect(
            x: left ? area.width - layout.padRight - width : layout.padLeft,
            y: low - height, width: width, height: height)
          precondition(layout.avoidsFold(stick) && layout.avoidsFold(power))
          precondition(!stick.intersects(power) && stick.height >= layout.pads)
          precondition(stick.width >= layout.pads && stick.minY > layout.top + 46)
        }
      }
    }
    print(
      "PASS • radial response, detent, simultaneous contacts, release isolation, both camera corners and fold axes"
    )
  }
}
