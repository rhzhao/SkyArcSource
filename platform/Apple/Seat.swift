import simd
import SkyArcHost

/// Give both eyes the same predicted head transform relative to the recentered seat.
/// Use the compositor-supplied per-eye transforms and asymmetric projections.
public struct Seat {
    public let viewProjection: simd_float4x4
    public let origin: SIMD3<Float>
    public init?(snapshot: ArcFrame, seatFromHead: simd_float4x4, headFromEye: simd_float4x4, projection: simd_float4x4) {
        guard snapshot.tick > 0 else { return nil }
        var e = ArcEye()
        e.attitude = snapshot.attitude
        Self.store(seatFromHead, into: &e.seatFromHead)
        Self.store(headFromEye, into: &e.headFromEye)
        Self.store(projection, into: &e.projection)
        let out = arc_camera(e)
        guard out.valid == 1 else { return nil }
        viewProjection = withUnsafeBytes(of: out.viewProjection) { $0.loadUnaligned(as: simd_float4x4.self) }
        origin = SIMD3(out.origin.0,out.origin.1,out.origin.2)
    }
    private static func store<T>(_ mat: simd_float4x4, into field: inout T) {
        withUnsafeMutableBytes(of: &field) { dst in
            withUnsafeBytes(of: mat) { dst.copyBytes(from: $0) }
        }
    }
}
