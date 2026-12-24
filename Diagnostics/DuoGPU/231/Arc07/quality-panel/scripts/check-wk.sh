#!/bin/zsh
set -eu
name=$1
width=$2
js="$Q/tmp/wk-$name.js"
{
echo "void (async function(){const log=m=>window.webkit.messageHandlers.results.postMessage(m);"
cat "$Q/scripts/check.js"
echo "
try{ log('start '+navigator.userAgent+' width '+innerWidth);let result=await check();log('pass: '+JSON.stringify(result))}
catch(err){log('fail: '+err.message+' '+err.stack)}
})()"
} > "$js"
"$D/web-review/tmp/WebPhotoCheck5" "$OUT/index.html" "$js" $width >"$Q/qa/wk-$name.log" 2>&1 || { head -c 600 "$Q/qa/wk-$name.log";exit 1; }
head -c 250 "$Q/qa/wk-$name.log"
