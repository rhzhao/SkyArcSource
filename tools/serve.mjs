import {createServer} from 'node:http'
import {readFileSync} from 'node:fs'
import {networkInterfaces} from 'node:os'
import {fileURLToPath} from 'node:url'
process.chdir(fileURLToPath(new URL('..',import.meta.url)))
const lan=process.argv.includes('--lan')
const port=Number(process.env.PORT||(lan?4174:4173))
const host=lan?'0.0.0.0':'127.0.0.1'
const server=createServer((req,res)=>{
 if(req.url==='/favicon.ico')return res.writeHead(204).end()
 if(!['GET','HEAD'].includes(req.method))return res.writeHead(405).end()
 if(!['/','/index.html'].includes(req.url.split('?')[0]))return res.writeHead(404).end()
 try{
   const file=readFileSync('dist/index.html')
   res.writeHead(200,{'content-type':'text/html; charset=utf-8','content-length':file.byteLength,'cache-control':'no-store'})
   res.end(req.method==='HEAD'?undefined:file)
 }catch{res.writeHead(503).end('Please build SkyArc first')}
})
server.on('error',err=>{console.error(err.code==='EADDRINUSE'?'端口已占用，可设置 PORT 环境变量更换端口。':err.message);process.exitCode=1})
server.listen(port,host,()=>{
 console.log('SkyArc   http://127.0.0.1:'+port+'/')
 if(lan){
   console.log('在同一局域网的手机浏览器中打开 Mac 所用网络的地址')
   for(const device of Object.values(networkInterfaces()).flat()){
     if(device.family==='IPv4'&&!device.internal&&/^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(device.address))console.log('http://'+device.address+':'+port+'/')
   }
 }
 console.log('Ctrl+C  停止服务')
})
