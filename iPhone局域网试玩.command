#!/bin/zsh
cd -- "${0:A:h}" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v node >/dev/null; then
  echo '请先安装 Node.js，或在 Mac 上双击 dist/index.html 直接运行。'
  exit 1
fi
echo '将通过当前局域网提供 SkyArc 游戏页面。请仅在可信网络中使用。'
exec node tools/serve.mjs --lan
