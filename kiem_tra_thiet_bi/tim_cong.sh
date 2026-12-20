#!/usr/bin/env bash
if [ -n "$PORT" ]; then
  echo "$PORT"
  exit 0
fi
for p in /dev/ttyACM* /dev/ttyUSB*; do
  [ -e "$p" ] && { echo "$p"; exit 0; }
done
exit 1
