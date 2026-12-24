set -e
../../../.local/py128/bin/python draw.py "$@"
for i in "$@"; do sips -Z 980 0$i.png --out ../../../.local/r143/0$i-v5.png >/dev/null; done
