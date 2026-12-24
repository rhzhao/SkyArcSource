// Embed the compressed survey locally. The finished HTML never fetches a tile.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {resolve} from 'node:path'
process.chdir(fileURLToPath(new URL('../..',import.meta.url)))
const text=p=>readFileSync(p,'utf8')
const html=text('tools/atlas/view.html').replace('@@data@@',()=>text('.local/atlas/payload.txt')).replace('@@panel@@',()=>text('tools/atlas/editor.html')).replace('@@css@@',()=>text('tools/atlas/editor.css')).replace('@@code@@',()=>['plan.js','editor.js','map.js'].map(f=>text('tools/atlas/'+f)).join('\n;\n'))
mkdirSync('reports/096',{recursive:true})
writeFileSync('reports/096/SkyArc-Atlas.html',html)
writeFileSync('reports/096/SkyArc-Editor.html',html.replace('<html lang="zh-CN">','<html lang="zh-CN" data-edit="1">'))
console.log(resolve('reports/096/SkyArc-Atlas.html'))
