T=/Volumes/SkyArcStorage/Temp/Review1221/O1/target
B=/Volumes/SkyArcStorage/Workspace/SkyArcEngine/graphics/src/apple/bench218
find $T -name hardware.metal -path "*sky-arc*" | xargs ls -lat
O=$(dirname $(find $T/aarch64-apple-ios -name hardware.metal | head -1))
for f in hardware daylight night nocturnal clear_dusk; do echo "$f $(wc -l < $O/$f.metal) $(wc -l < $B/$f.metal) difflines=$(diff $O/$f.metal $B/$f.metal | grep -c '^[<>]')"; done
diff $O/hardware.metal $B/hardware.metal | head -40 | cut -c1-200
