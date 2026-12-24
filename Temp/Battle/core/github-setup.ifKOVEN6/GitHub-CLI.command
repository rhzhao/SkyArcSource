#!/bin/zsh
set -o pipefail
unset GH_TOKEN GITHUB_TOKEN
export GH_NO_UPDATE_NOTIFIER=1 GH_NO_EXTENSION_UPDATE_NOTIFIER=1
cd "$HOME"
printf '本机 GitHub CLI 登录 · 已打开的 Chrome 网页可直接使用\n请核对下方一次性设备码，在 https://github.com/login/device 按 ⌘V 粘贴，然后确认授权。\n无需手机。请让这个终端窗口保持打开，直至授权成功。\n\n'
"$HOME/.local/bin/gh" auth login --hostname github.com --git-protocol https --web --clipboard </dev/null 2>&1 | cat
resultcode=$?
if ((resultcode == 0)); then
printf '\n登录成功。可以关闭这个窗口了。\n'
else
printf '\n未完成登录。\n'
fi
exit "$resultcode"
