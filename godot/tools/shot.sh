#!/bin/bash
# Render one frame of the 3D replay to a PNG and quit (re-imports first, kills a hung run after 90 s).
#   tools/shot.sh /abs/out.png --tick=3000 --cam=overview --layers=+veins
G=/Applications/Godot.app/Contents/MacOS/Godot
cd "$(dirname "$0")/.." || exit 1
"$G" --headless --path . --import > /tmp/godot_import.log 2>&1
grep -E "SCRIPT ERROR|Parse Error" /tmp/godot_import.log | head -10
"$G" --path . --resolution "${RES:-1600x900}" -- --shot="$1" "${@:2}" &
pid=$!
( sleep "${TIMEOUT:-90}"; kill $pid 2>/dev/null ) > /dev/null 2>&1 &
watchdog=$!
wait $pid
pkill -P $watchdog 2>/dev/null; kill $watchdog 2>/dev/null
exit 0
