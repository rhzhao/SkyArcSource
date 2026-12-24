#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p .build
xcrun clang++ -O3 -std=c++17 -c Core/Flight.cpp -o .build/render-core.o
xcrun swiftc -O -whole-module-optimization -module-cache-path .build/render-modules \
    -import-objc-header Core/Flight.h App/Mesh.swift App/Airport.swift App/Terrain.swift App/Forest.swift App/City.swift \
    App/Environment.swift App/FlightAudio.swift App/Lighting.swift App/Engine.swift \
    Checks/Render.swift .build/render-core.o -lc++ -o .build/render
.build/render --silent "$@"
