set -e
export LOD_HOME=$PWD
mkdir data/test-$1
ln -s ../pages data/test-$1/pages
ln -s ../$1 data/test-$1/lod
sed -e 's@R="$(cd .*@R="$(cd .. \&\& pwd)"@' -e "s@LOD_DATA=\"\$L/data\"@LOD_DATA=\"\$L/data/test-$1\"@" ../lab.sh >tmp/render-$1.sh
LOD_ARMS=today,1 LOD_POINTS=211,325,490,565 LOD_TRUTH=64 LOD_SHIFTS=8 bash tmp/render-$1.sh lod01_quality $1
