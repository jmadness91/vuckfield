#!/bin/sh
# Waits for textures' push turn: pushq.py wait, again while it exits 3.
cd /c/source/vuckfield-textures || exit 9
while true; do
  pipeline/.venv/Scripts/python -I world-builder/pushq.py wait textures
  rc=$?
  [ "$rc" -ne 3 ] && { echo "wait exit $rc at $(date +%H:%M:%S)"; exit $rc; }
done
