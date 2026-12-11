#!/bin/sh
# One watcher for session 10: lines of the preview build's log (each region, or a traceback), main's head moving, and
# UnrealEditor starting or stopping. Each event is one stdout line.
S=/c/Users/jnutk/AppData/Local/Temp/claude/e5e76f4691bb8aea/e2f3177e-4d84-411f-a96f-b7a40b7752b3/scratchpad/textures-s10
LOG=$S/pv127_build.log
seen=0
head=$(git -C /c/source/vuckfield-textures rev-parse origin/main)
ue=$(tasklist | grep -ci unrealeditor)
n=0
while true; do
  lines=$(wc -l < "$LOG" 2>/dev/null || echo 0)
  if [ "$lines" -gt "$seen" ]; then
    sed -n "$((seen + 1)),${lines}p" "$LOG" | grep -E "s \{|s null|Traceback|Error|error" | sed 's/^/build: /'
    seen=$lines
  fi
  if [ $((n % 15)) -eq 0 ]; then
    git -C /c/source/vuckfield-textures fetch -q origin main 2>/dev/null || true
    h=$(git -C /c/source/vuckfield-textures rev-parse origin/main)
    if [ "$h" != "$head" ]; then
      echo "main: $(git -C /c/source/vuckfield-textures log --oneline -1 "$h")"
      head=$h
    fi
  fi
  u=$(tasklist | grep -ci unrealeditor)
  if [ "$u" != "$ue" ]; then
    if [ "$u" -gt 0 ]; then echo "UnrealEditor started $(date +%H:%M)"; else echo "UnrealEditor stopped $(date +%H:%M)"; fi
    ue=$u
  fi
  n=$((n + 1))
  sleep 2
done
