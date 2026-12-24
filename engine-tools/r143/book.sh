set -eu
export PYTHONPATH="$(cat .local/r143/tmp)/pdfdeps"
.local/py128/bin/python reports/world143/reader/build.py
