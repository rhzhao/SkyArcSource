#!/bin/zsh
set -eu
export TMPDIR=$PWD/.runtime
export HOME=$PWD/.runtime
for p in "$@";do
  name=${p%.html}
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --disable-gpu --use-gl=disabled --disable-webgl --disable-software-rasterizer --disable-3d-apis --disable-background-networking --disable-sync --disable-default-apps --disable-extensions --disable-component-update --disable-crash-reporter --no-first-run --no-default-browser-check --disable-breakpad --user-data-dir="$PWD/.runtime/profile" --disk-cache-dir="$PWD/.runtime/cache" --host-resolver-rules='MAP * ~NOTFOUND' --disable-javascript --hide-scrollbars --force-device-scale-factor=1 --window-size=1560,1250 --screenshot="$PWD/$name.png" "file://$PWD/$p" 2>&1 | grep -E 'ERROR|written|failed|crash' | tail -n 2
done
