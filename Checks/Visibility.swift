import Foundation

// Validate CPU-side index spans against the original, unculled terrain.
@main
struct VisibilityTests {
    static func main() {
        var count = 0
        for row in stride(from:-3,through:Mesh.gridDepth+3,by:7) {
            for dz: Float in [-1,-0.5,0,0.5,1] {
                for spread: Float in [0,0.3,0.5,1.5] {
                    let eye = Mesh.minZ + (Float(row)+0.2)*Mesh.gridSpacing
                    let rows = Mesh.visibleRows(eye:eye,forward:dz,spread:spread)
                    precondition(rows.lowerBound >= 0 && rows.upperBound <= Mesh.gridDepth)
                    for i in 0..<Mesh.gridDepth where !rows.contains(i) {
                        let start = Mesh.minZ+Float(i)*Mesh.gridSpacing
                        let end = start+Mesh.gridSpacing
                        precondition((end < eye && dz-spread > 0) || (start > eye && dz+spread < 0))
                    }
                    count += 1
                }
            }
        }
        let start = Mesh.visibleRows(eye:-2057,forward:0.988,spread:0.09)
        print("PASS: \(count) terrain visibility cases. Initial chase view submits \(start.count) of \(Mesh.gridDepth) rows.")
    }
}
