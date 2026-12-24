#!/bin/sh
set -eu
cd "$(dirname "$0")"
mkdir -p .build
xcrun clang++ -O3 -std=c++17 -c Core/Flight.cpp -o .build/streaming-core.o
xcrun swiftc -O -whole-module-optimization -module-cache-path .build/modules -import-objc-header Core/Flight.h App/Mesh.swift App/Airport.swift App/Terrain.swift App/Forest.swift App/City.swift Checks/Streaming.swift .build/streaming-core.o -lc++ -o .build/streaming
.build/streaming
