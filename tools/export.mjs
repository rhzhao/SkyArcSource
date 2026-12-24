// Reuse the SkyArc procedural geometry builder with a file sink in place of Metal buffers.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {execFileSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
process.chdir(fileURLToPath(new URL('..',import.meta.url)))
const source=readFileSync(process.argv[2]||'../SkyArc/App/Mesh.swift','utf8')
const geometry=source.slice(source.indexOf('private final class Airframe'))
if(!geometry.startsWith('private final'))throw Error('Expected SkyArc 0.7 Airframe')
mkdirSync('.build',{recursive:true})
const swift='import Foundation\nimport simd\n'+source.slice(source.indexOf('typealias V3'),source.indexOf('struct Mesh'))+geometry+`
private func writeMesh(_ body: Airframe, _ name: String) {
    var unique = [Vertex](), lookup = [Vertex:UInt16](), indices = [UInt16]()
    for i in body.indices {
        let v = body.vertices[Int(i)]
        if lookup[v] == nil {
            lookup[v] = UInt16(unique.count)
            unique.append(v)
        }
        indices.append(lookup[v]!)
    }
    var bytes = Data()
    [UInt32(unique.count),UInt32(indices.count)].withUnsafeBytes {bytes.append(contentsOf:$0)}
    unique.withUnsafeBytes {bytes.append(contentsOf:$0)}
    indices.withUnsafeBytes {bytes.append(contentsOf:$0)}
    try! bytes.write(to:URL(fileURLWithPath:"assets/"+name+".mesh"))
    print(name, unique.count,"vertices,",indices.count/3,"triangles")
}
private let body=Airframe(), gear=Airframe()
body.spine()
gear.strut(mount:V3(0,-0.28,4.65), x:0, radius:0.30)
for s:Float in [-1,1] {
    body.wing(s,isTail:false)
    body.wing(s,isTail:true)
    body.fairing(s)
    body.fin(s)
    gear.strut(mount:V3(1.40*s,-0.25,-2.35), x:1.87*s, radius:0.40)
}
writeMesh(body, "arc")
writeMesh(gear, "gear")
`
writeFileSync('.build/main.swift',swift)
execFileSync('xcrun',['swiftc','-O','-module-cache-path','.build/modules','.build/main.swift','-o','.build/export'],{stdio:'inherit'})
execFileSync('.build/export',[],{stdio:'inherit'})
