import {execFileSync} from 'node:child_process'
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
process.chdir(fileURLToPath(new URL('..',import.meta.url)))
mkdirSync('dist',{recursive:true})
execFileSync('node_modules/.bin/esbuild',['src/main.js','--bundle','--minify','--format=iife','--loader:.bin=binary','--loader:.mesh=binary','--target=safari16,chrome105','--outfile=.build/full.js'],{stdio:'inherit'})
const src=readFileSync('.build/full.js','utf8')
const html=readFileSync('src/shell.html','utf8').replace('/* CSS */',()=>readFileSync('src/style.css','utf8')).split('/* JS */').join('/* '+readFileSync('node_modules/three/LICENSE','utf8')+' */\n'+src)
writeFileSync('dist/index.html',html)
writeFileSync('dist/THREE-LICENSE.txt',readFileSync('node_modules/three/LICENSE'))
console.log('Built self-contained dist/index.html',Math.round(html.length/1024),'KiB')
