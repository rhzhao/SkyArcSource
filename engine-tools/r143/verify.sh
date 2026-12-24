source tools/rust-env.sh
tmp=$(cat .local/r142/tmp)
xcodebuild -project platform/Apple/SkyArc.xcodeproj -scheme SkyArc -configuration Release -destination "platform=iOS Simulator,id=${IOS_SIM:?set IOS_SIM}" -derivedDataPath "$tmp/UI" -parallel-testing-enabled NO -only-testing:FlightUITests/FlightUITests/testStudio test >.local/r143/ui.log 2>&1; result=$?; grep -E ': error:|Test Case|TEST (SUCCEEDED|FAILED)' .local/r143/ui.log|tail -16|cut -c1-220;exit $result
