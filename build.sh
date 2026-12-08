#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ "$(uname -s)/$(uname -m)" != Darwin/arm64 ]]; then
  echo "请在 Apple 芯片的 Mac 上构建。" >&2
  exit 1
fi
out="$PWD/build/GTA6字幕.app"
mkdir -p build
if [[ -e "$out" ]]; then
  echo "目标已存在，请先移走 $out 再重新构建。" >&2
  exit 1
fi
stage=$(mktemp -d "$PWD/build/stage.XXXXXX")
trap 'rm -rf "$stage"' EXIT
app="$stage/GTA6字幕.app"
res="$app/Contents/Resources"
mkdir -p "$app/Contents/MacOS" "$res"
cp assets/GameSub.icns "$res/"
cp Info.plist "$app/Contents/"
cp host.py "$res/"
cp -R gamesub "$res/"
cp LICENSE "$res/GameSub-LICENSE"
export MACOSX_DEPLOYMENT_TARGET=14.0
xcrun swiftc -O -swift-version 5 -parse-as-library -target arm64-apple-macos14.0 Mac.swift -o "$app/Contents/MacOS/GameSubMac"
xcrun clang++ -std=c++20 -O3 -dynamiclib native/compat/{compat,peak_loops,npc_sqlite}.cpp -o "$res/gamesub/libgamesub_compat.dylib"
xcrun clang++ -std=c++20 -O3 -dynamiclib native/stream/stream.cpp -o "$res/gamesub/libgs_stream_native.dylib"
# Bundle a relocatable CPython runtime so the app can find it after moving.
uv python install 3.12
interpreter=$(uv python find --managed-python 3.12)
runtime=$("$interpreter" -c 'from pathlib import Path; import sys; print(Path(sys.base_prefix).resolve())')
ditto "$runtime" "$res/python"
uv pip install --python "$res/python/bin/python3.12" --target "$res/deps" -r requirements.txt
PYTHONPATH="$res/deps" "$res/python/bin/python3.12" -B -c 'import numpy, scipy, numba, soundfile, zstandard'
codesign --force --sign - "$app"
codesign --verify --strict "$app"
mv "$app" "$out"
echo "已生成 $out"
