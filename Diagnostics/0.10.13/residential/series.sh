set -e
for k in 1AAAA 2AMMA 3MAAM 4AAAA 5AMMA 6AAAA; do
    for j in 1 2 3 4;do
        x=${k:$j:1}
        folder=short${k:0:1}$j$x
        sky_phone city "$folder" "$x" 06 || exit
        grep '^06,' "$P/$folder/data/results.csv" |cut -d, -f6-9,19-20
    done
done
