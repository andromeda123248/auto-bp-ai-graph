#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
case "$1" in
start)
  unzip -qo project.zip -d project
  mkdir -p project/Assets/Editor
  cp AutoBPProductionBuild.cs project/Assets/Editor/
  version=$(awk '/^m_EditorVersion:/{print $2; exit}' project/ProjectSettings/ProjectVersion.txt | tr -d '\r')
  unity="/Applications/Unity/Hub/Editor/$version/Unity.app/Contents/MacOS/Unity"
  "$unity" -batchmode -quit -projectPath "$PWD/project" -buildTarget iOS -executeMethod AutoBPProductionBuild.Run -autoBPSimulator -autoBPOutput "$PWD/xcode" -logFile "$PWD/unity.log"
  uid=$(xcrun simctl list devices available -j | python3 -c 'import json,sys; d=[x for k,ds in json.load(sys.stdin)["devices"].items() if "iOS" in k for x in ds if "iPhone" in x["name"]];print(sorted(d,key=lambda x:(x["state"]!="Booted",x["name"]!="iPhone 13 Pro"))[0]["udid"])')
  echo "$uid" > udid
  xcrun simctl boot "$uid" 2>/dev/null || true
  xcrun simctl bootstatus "$uid" -b
  xcodebuild -project xcode/Unity-iPhone.xcodeproj -scheme Unity-iPhone -configuration Debug -destination "id=$uid" -derivedDataPath derived CODE_SIGNING_ALLOWED=NO > xcode.log
  app=$(find derived/Build/Products -maxdepth 2 -name '*.app' | head -1)
  bundle=$(/usr/libexec/PlistBuddy -c 'Print CFBundleIdentifier' "$app/Info.plist")
  xcrun simctl install "$uid" "$app"
  xcrun simctl terminate "$uid" "$bundle" 2>/dev/null || true
  xcrun simctl launch --stdout="$PWD/stdout.log" --stderr="$PWD/stderr.log" "$uid" "$bundle"
  echo "$uid"
  ;;
frame) xcrun simctl io "$(cat udid)" screenshot "$PWD/$2" ;;
tap|swipe)
  uid=$(cat udid)
  # idb expects logical points, Simulator screenshots use physical pixels.
  scale=$(idb describe --udid "$uid" --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["screen_dimensions"]["density"])')
  action=$1;shift;points=()
  for v in "$@";do points+=("$(awk -v v="$v" -v s="$scale" 'BEGIN{printf "%d",v/s}')");done
  idb ui "$action" --udid "$uid" "${points[@]}"
  ;;
logs) cat stdout.log stderr.log > player.log ;;
esac
