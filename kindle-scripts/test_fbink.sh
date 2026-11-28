#!/bin/sh
# Name: Test FBInk
# Author: dungaipro2025
# DontUseFBInk

FBINK=""
for p in /mnt/us/libkh/bin/fbink /usr/bin/fbink /mnt/us/fbink; do
    if [ -x "$p" ]; then
        FBINK="$p"
        break
    fi
done

if [ -z "$FBINK" ]; then
    exit 1
fi

"$FBINK" -c -f -m -y 10 "KINDLE DASHBOARD - FBINK OK!"
"$FBINK" -m -y 13 "San sang hien thi lich & todo!"
sleep 4
