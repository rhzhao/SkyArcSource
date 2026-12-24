set -e
export LOD_HOME=$PWD
. ../env.sh
(cd kit/lab && CARGO_TARGET_DIR=$L/target/lab cargo build --release)
mkdir data/$1
sed -e 's@^\. .*env.sh"@. ../env.sh@' -e "s@data/lod@data/$1@g;s@tmp/b@tmp/$1-b@g;s@data/build.csv@$1.csv@" ../pages.sh > tmp/$1.sh
time bash tmp/$1.sh
