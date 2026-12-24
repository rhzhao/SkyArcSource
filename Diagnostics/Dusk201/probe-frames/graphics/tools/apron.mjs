// Read the original Web 0.7.4 airport's architectural surfaces only.
// Run as "node graphics/tools/apron.mjs file.json", or via apron.py.
import { createRequire } from "node:module"
import { resolve } from "node:path"
import { fileURLToPath } from "node:url"
import { runInThisContext } from "node:vm"
import { readFileSync, writeFileSync } from "node:fs"

const base = fileURLToPath(new URL("../../../SkyArcWeb/", import.meta.url))
const web = resolve(process.env.SKYARC_WEB || base)
const pkg = resolve(web, "package.json")
if (JSON.parse(readFileSync(pkg)).version !== "0.7.4") throw Error("SkyArcWeb 0.7.4 required")
// Keep the user's source files intact. The rigs and catering traffic from
// the Web renderer would collide with the wider native taxiway and new fleet.
let source = readFileSync(resolve(web, "src/airport.js"), "utf8")
source = source.replace(/import \{aircraft,jetway,vehicle,beltLoader\}[^\n]+/,
  "const aircraft=()=>{},jetway=aircraft,vehicle=aircraft,beltLoader=aircraft")
const compiled = await createRequire(pkg)("esbuild").build({
  stdin: { contents: source + `
    const parts = {}
    for (const [name, draw] of Object.entries({
      '01 North concourse':(m,f)=>terminal(m,f,false),
      '02 South concourse':(m,f)=>terminal(m,f,true),
      '03 Tower and weather':controlTower,
      '04 Overhaul and fire crew':maintenance,
      '05 Freight and storage':(m,f)=>{
        let seed=516
        freight(m,f,()=>{seed=(seed*1664525+1013904223)>>>0;return seed/4294967296})
      },
      '06 Westerly stands':(m,f)=>structures(m.modules,m,f,[]),
      '07 Wind cones':(m,f)=>fieldFurniture(m,f,()=>24)
    })) {
       const main = new Kit(), detail = new Kit()
       main.modules = detail.modules = {place(){}}
       draw(main,detail)
       parts[name] = [main, detail].map(k => ({
         boxes:k.blocks.parts, vertices:k.xyz, colors:k.colors, index:k.index
       }))
    }
    globalThis.apronData = parts
  `, resolveDir:resolve(web,"src") },
  target:"es2020", bundle:true, write:false, format:"iife"
})
runInThisContext(compiled.outputFiles[0].text)
writeFileSync(process.argv[2], JSON.stringify(globalThis.apronData))
for (const [name,kits] of Object.entries(globalThis.apronData)) {
  console.log(name,...kits.map(k=>[k.boxes.length,k.index.length/3]))
}
