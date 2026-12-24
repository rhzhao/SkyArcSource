"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --disable-background-networking --no-first-run --disable-gpu --user-data-dir="$TMPDIR/chrome" --no-pdf-header-footer --print-to-pdf="$PWD/Materials.pdf" "file://$PWD/Materials.html" >"$TMPDIR/log" 2>&1
"$TMPDIR/check"
