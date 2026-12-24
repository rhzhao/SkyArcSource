set -eu
export PYTHONPATH="$(cat .local/r143/tmp)/pdfdeps"
.local/py128/bin/python reports/world143/base/verify.py
.local/py128/bin/python reports/world143/reader/build.py
node reports/world143/reader/check.js reports/world143/index.html
.local/py128/bin/python reports/world143/reader/verify.py
ls -lh reports/world143/{Velnar*,index.html}
