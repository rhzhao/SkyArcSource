// Geometry and response functions also run in the host-side regression tests.
import Foundation
import CoreGraphics

struct TouchLayout: Equatable {
  let area: CGSize
  let pads: CGFloat
  let throttle: CGFloat
  let leading: CGFloat
  let trailing: CGFloat
  let compact: Bool
  let slim: Bool
  let divided: Bool
  let gearBeside: Bool
  let padLeft: CGFloat
  let padRight: CGFloat
  let stackPower: Bool
  let top: CGFloat
  let bottom: CGFloat
  let divider: CGRect?
  let large: Bool

  // Keep the touch surface fixed while the visual stick follows the thumb.
  func stickZone(left: Bool) -> CGRect {
    let half = area.width * 0.5
    var y = max(top + 56, area.height / 3)
    var edge = half
    if let divider {
      if divided { edge = left ? min(half, divider.minX - 6) : max(half, divider.maxX + 6) }
      else { y = max(y, divider.maxY + 7) }
    }
    let x = left ? padLeft : edge
    let end = left ? edge : area.width - padRight
    return CGRect(x: x, y: y, width: max(1, end - x), height: max(1, area.height - bottom - y))
  }

  // Vertical bounds respect the Home indicator. On 27.1+ the horizontal
  // space is measured separately for the toolbar and for the lower controls.
  init(
    _ area: CGSize, obstructions: [CGRect] = [], fold: CGRect? = nil, large: Bool = false,
    safeLeft: CGFloat = 0, safeRight: CGFloat = 0
  ) {
    self.area = area
    self.large = large
    let frame = CGRect(origin: .zero, size: area)
    let blocked = obstructions.map { frame.intersection($0) }.filter { !$0.isNull }
    let horizontal = fold.flatMap { $0.width > $0.height ? $0 : nil }
    let vertical = fold.flatMap { $0.width <= $0.height ? $0 : nil }
    divider = fold
    divided = vertical != nil
    let side: CGFloat = area.width >= 850 ? 26 : 18
    // A cold launch on the outer display can have a side inset before
    // SwiftUI publishes any occlusion regions. Keep the toolbar clear.
    var left = max(side, safeLeft > 0 ? safeLeft + 6 : 0)
    var right = max(side, safeRight > 0 ? safeRight + 6 : 0)
    var above: CGFloat = 9
    for box in blocked {
      if box.minX < 0.20 * area.width {
        left = max(left, box.maxX + 6)
      } else if box.maxX > 0.8 * area.width {
        right = max(right, area.width - box.minX + 6)
      } else if box.minY < 48 {
        above = max(above, box.maxY + 6)
      }
    }
    leading = left
    trailing = right
    top = above
    bottom = area.height > 500 ? 17 : 9
    let available = area.width - left - right
    let half =
      vertical.map { min($0.minX - left, area.width - right - $0.maxX) - 6 } ?? available * 0.5
    compact = available < 606 || half < 282
    slim = available < 463 || half < 208
    let topOfPads = max(above + 52, horizontal.map { $0.maxY + 7 } ?? 0)
    let room = area.height - bottom - topOfPads
    // Rudder lives under the throttle. Reserve its row before stacking buttons.
    let desired = min(
      large ? 178 : 148, area.width * (large ? 0.215 : 0.164),
      max(100, area.height * (large ? 0.39 : 0.329)))
    pads = max(82, min(half - 2, desired, room))
    gearBeside = room < 273 || area.height < 382
    stackPower = room >= 382
    let overhead: CGFloat = 54 + (gearBeside ? 56 : (stackPower ? 160 : 108))
    throttle = max(64, min(max(94, pads * 0.93), room - overhead))
    let padStart = min(area.height / 3, area.height - bottom - (throttle + overhead))
    // A corner camera blocks the toolbar only. Reclaim free space
    // below it for the grip rather than covering live instruments.
    // With the landscape-right corner camera, the leading-only inset
    // protects the upper corner. In landscape-left protect the lower
    // trailing grip too. Preserve ordinary phones' symmetric insets.
    var l = safeRight > 0 ? max(side, safeLeft) : side
    var r = max(side, safeRight > 0 ? safeRight + 6 : 0)
    for box in blocked where box.maxY + 7 > padStart {
      if box.minX < area.width * 0.21 { l = max(l, box.maxX + 6) }
      if box.maxX > area.width * 0.79 { r = max(r, area.width - box.minX + 6) }
    }
    padLeft = l
    padRight = r
  }

  func avoidsFold(_ target: CGRect) -> Bool {
    guard let divider else { return true }
    return !divider.intersects(target)
  }
}

enum TouchResponse {
  // A continuous radial dead zone keeps pitch and roll isotropic and
  // keeps full deflection reachable. iOS positive y = pull back.
  static func stick(_ point: CGPoint, from center: CGPoint, diameter: CGFloat) -> CGSize {
    let x = point.x - center.x
    let y = point.y - center.y
    let r = hypot(x, y)
    let range = max(1, diameter * 0.355)
    let dead = max(3, range * 0.082)
    if r <= dead { return .zero }
    let u = min(1, (r - dead) / max(1, range - dead))
    let gain = u * (0.72 + 0.28 * u * u) / r
    return CGSize(width: x * gain, height: y * gain)
  }
  static func yaw(_ x: CGFloat, width: CGFloat) -> CGFloat {
    let v = (x - width / 2) / max(1, width * 0.36)
    return min(1, max(0, (abs(v) - 0.08) / 0.92)) * (v < 0 ? -1 : 1)
  }
  static func power(_ y: CGFloat, height: CGFloat) -> CGFloat {
    let value = max(0, min(1.2, (1 - y / max(1, height)) * 1.2))
    // Five points either side of the dry-thrust stop.
    return abs(value - 1) < min(0.058, 6 / max(height, 1)) ? 1 : value
  }
}

// Tracks a contact from begin to release, independent of any other zone.
// IDs come from UITouch, never the unordered position in an event's touch set.
struct FingerTrack<ID: Hashable> {
  private(set) var owner: ID?
  private(set) var start = CGPoint.zero
  private(set) var last = CGPoint.zero
  private(set) var dragged = false
  mutating func begin(_ id: ID, at p: CGPoint) -> Bool {
    guard owner == nil else { return false }
    owner = id
    start = p
    last = p
    dragged = false
    return true
  }
  mutating func move(_ id: ID, to p: CGPoint) -> CGSize? {
    guard owner == id else { return nil }
    if hypot(p.x - start.x, p.y - start.y) > 6 { dragged = true }
    defer { last = p }
    return CGSize(width: p.x - last.x, height: p.y - last.y)
  }
  mutating func finish(_ id: ID) -> Bool {
    guard owner == id else { return false }
    owner = nil
    return true
  }
}

#if os(iOS)
import SwiftUI
import UIKit

// Using independent UIKit views avoids SwiftUI's parent drag recognizer
// stealing a finger from a held brake, throttle or the spring-loaded stick.
struct FingerArea: UIViewRepresentable {
  enum Phase { case down, move, release, cancel }
  struct Sample {
    let phase: Phase
    let origin: CGPoint
    let windowPoint: CGPoint
    let point: CGPoint
    let delta: CGSize
    let dragged: Bool
    let size: CGSize
    var ended: Bool { phase == .release || phase == .cancel }
  }
  let identifier: String
  let label: String
  var value: String = ""
  var receive: (Sample) -> Void
  func makeUIView(context: Context) -> Contact {
    let v = Contact()
    v.backgroundColor = .clear
    v.isMultipleTouchEnabled = true
    v.isExclusiveTouch = false
    v.isAccessibilityElement = !label.isEmpty
    v.accessibilityIdentifier = identifier
    v.accessibilityLabel = label
    v.accessibilityTraits = [.allowsDirectInteraction]
    return v
  }
  func updateUIView(_ view: Contact, context: Context) {
    view.receive = receive
    view.accessibilityValue = value
  }
  static func dismantleUIView(_ v: Contact, coordinator: ()) {
    v.receive = nil
  }
  final class Contact: UIView {
    var receive: ((Sample) -> Void)?
    private var contact = FingerTrack<ObjectIdentifier>()
    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent?) {
      guard let t = touches.first else { return }
      let p = t.location(in: self)
      guard contact.begin(ObjectIdentifier(t), at: p) else { return }
      receive?(Sample(phase: .down, origin: p, windowPoint: t.location(in: nil), point: p, delta: .zero, dragged: false, size: bounds.size))
    }
    private func send(_ phase: Phase, _ touches: Set<UITouch>) {
      for t in touches {
        let p = t.location(in: self)
        let id = ObjectIdentifier(t)
        guard let diff = contact.move(id, to: p) else { continue }
        if phase == .cancel || phase == .release { _ = contact.finish(id) }
        receive?(
          Sample(phase: phase, origin: contact.start, windowPoint: t.location(in: nil), point: p, delta: diff, dragged: contact.dragged, size: bounds.size)
        )
      }
    }
    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent?) {
      send(.move, touches)
    }
    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent?) {
      send(.release, touches)
    }
    override func touchesCancelled(_ touches: Set<UITouch>, with event: UIEvent?) {
      send(.cancel, touches)
    }
  }
}

extension GeometryProxy {
  func layout(large: Bool, safe: EdgeInsets = .init()) -> TouchLayout {
    var avoid: [CGRect] = []
    var split: CGRect?
    if #available(iOS 27.1, *) {
      // ReservedRegion.frame already includes the interaction margins.
      avoid = reservedRegions(kind: .occlusion).map(\.frame)
      split = reservedRegions(kind: .division).first?.frame
    }
    return TouchLayout(
      size, obstructions: avoid, fold: split, large: large,
      safeLeft: safe.leading, safeRight: safe.trailing)
  }
}
#endif
