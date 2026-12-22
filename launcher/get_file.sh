#!/bin/sh
# get_file.sh URL SHA256 DESTINATION: downloads one file, picks up where it left off, and checks it is intact.
set -u
url=$1; sum=$2; dest=$3
[ -f "$dest" ] && { echo "already have $dest"; exit 0; }
mkdir -p "$(dirname "$dest")"
tries=0
until curl -sSfL -C - --speed-limit 20000 --speed-time 60 --connect-timeout 20 -o "$dest.part" "$url"; do
  tries=$((tries + 1)); [ $tries -ge 40 ] && { echo "gave up on $dest"; exit 1; }
  sleep 10
done
if [ "$sum" = - ] || [ "$(shasum -a 256 "$dest.part" | cut -d' ' -f1)" = "$sum" ]; then mv "$dest.part" "$dest"; echo "ok $dest"
else echo "CHECKSUM MISMATCH $dest"; exit 1; fi
