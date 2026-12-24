const fs=require('fs'),path=require('path'),{pathToFileURL}=require('url');
const {RTB,D,DEL}=process.env;
(async()=>{
const {marked}=await import(pathToFileURL(require.resolve(RTB+'/node/node_modules/marked')).href)
const md=fs.readFileSync(DEL+'/Report.md','utf8');const links=[];
let article=marked.parse(md,{gfm:true,breaks:false});
article=article.replace(/<h2>(.*?)<\/h2>/g,(_,heading)=>{
 const id='s'+(links.length+1);
 links.push('<a href="#'+id+'">'+heading+'</a>');
 return '<h2 id="'+id+'">'+heading+'</h2>';
}).replaceAll('<table>','<div class="scroll"><table>').replaceAll('</table>','</table></div>').replaceAll('<img ','<img loading="lazy" decoding="async" ');
article=article.replace(/(<h1>.*?<\/h1>\s*)<p>(.*?)<\/p>/,(_,h,body)=>h+'<div class="jump">'+body.replaceAll('　·　','')+'</div>');
const html=`<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>SkyArc · iPhone Duo 三版本实测报告</title><style>
:root{color-scheme:light dark;--ink:#202d38;--bg:#f9f9f6;--sub:#465d68;--line:#d2dcde;--cell:#eef3f2;--accent:#036864;--second:#9a5023}
@media(prefers-color-scheme:dark){:root{--ink:#e6ecf1;--bg:#10161d;--sub:#a7bbc6;--line:#34444f;--cell:#1f2c36;--accent:#85e5d4;--second:#ffcd8d}}
*{box-sizing:border-box}body{margin:0 auto;max-width:1380px;padding:0 clamp(15px,4vw,60px);font:16px/1.86 -apple-system,BlinkMacSystemFont,"PingFang SC","Helvetica Neue",sans-serif;background:var(--bg);color:var(--ink);font-variant-numeric:tabular-nums}
a{color:var(--accent);text-underline-offset:4px;text-decoration-thickness:1px}a:hover{text-decoration:underline 2px}
header{padding:24px 0 16px;display:flex;gap:12px;align-items:center;justify-content:space-between;color:var(--sub);font-size:13px;letter-spacing:.02em;border-bottom:1px solid var(--line)}
header a{font-size:15px;white-space:nowrap;font-weight:600}nav{position:sticky;top:0;background:var(--bg);display:flex;white-space:nowrap;gap:20px;overflow-x:auto;padding:11px 1px;border-bottom:1px solid var(--line);z-index:1}nav a{font-size:13px;text-decoration:none}h1{font-size:clamp(26px,4vw,39px);line-height:1.34;margin:26px 0 19px;letter-spacing:-.04em}h2{font-size:clamp(20px,3vw,26px);line-height:1.35;scroll-margin-top:70px;padding-top:25px;margin:36px 0 16px;border-top:1px solid var(--line)}h3{font-size:18px;margin:20px 0 10px}p,ul,ol{max-width:70em;margin:12px 0}li{padding-left:4px}strong{font-weight:650}blockquote{margin:15px 0;padding:5px 15px;border-left:3px solid var(--second);color:var(--sub);background:var(--cell)}p code,li code{font-size:.89em;overflow-wrap:anywhere}table{width:100%;border-collapse:separate;border-spacing:0;font-size:14px;line-height:1.57;white-space:nowrap}th,td{padding:10px 12px;text-align:right;border-bottom:1px solid var(--line)}th{font-weight:650;color:var(--sub);background:var(--cell)}tr>:first-child{text-align:left;position:sticky;left:0;background:var(--bg);font-weight:550}th:first-child{background:var(--cell)}tr:last-child td{border:0}tr:hover td{background:var(--cell)}.scroll{overflow:auto;margin:12px 0 18px;border:1px solid var(--line);border-radius:9px}img{display:block;width:100%;height:auto;border-radius:7px}footer{margin:48px 0 12px;padding:18px 0;border-top:1px solid var(--line);display:flex;gap:24px;flex-wrap:wrap;font-size:14px}
.jump{display:flex;flex-wrap:wrap;gap:7px 22px;margin-bottom:20px}.jump a{white-space:nowrap;font-weight:500}@media(max-width:700px){.jump{display:grid;grid-template-columns:1fr 1fr;gap:5px 12px;margin-bottom:18px;font-size:14px}body{font-size:15px}nav{gap:13px}header{font-size:11px}header a{font-size:14px}th,td{padding:7px 8px}}@media print{nav,header,footer{display:none}.scroll{overflow:visible}table{font-size:9px;white-space:normal}th,td{padding:2px 4px}h2,h3{break-after:avoid}table,img,tr{break-inside:avoid}}
</style></head><body id="top"><header><span>SKYARC　/　A20 PRO　 ·　2026-12-18</span><a href="index.html">打开 56 组对照 ↗</a></header>
<nav>${links.join('')}</nav><main>${article}</main><footer><a href="#top">回到顶部</a><a href="index.html#catalog">截图索引</a><a href="data/legs.csv">逐段数据</a><a href="Report.md">Markdown 版</a></footer></body></html>`;
fs.writeFileSync(DEL+'/Report.html',html);
console.log(links.length,'sections',article.length,'characters');
})().catch(e=>{console.error(e);process.exit(1)})
