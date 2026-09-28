#!/usr/bin/env bash
# Drive a device from the shell (M3 device checks). DEVICE picks the adb serial.
# droid.sh tap "<text or content-desc>" | shot <name> | dump | type "<text>" | key <code>
source "${PA_SAKHA_ANDROID_ENV:-/run/media/tonibirat/EA1AD7931AD75AE1/pa-sakha-android/env.sh}"
D=${DEVICE:-emulator-5556}
S=${SHOTS:-${TMPDIR:-/tmp}}
dump() { adb -s $D shell uiautomator dump /sdcard/ui.xml >/dev/null 2>&1; adb -s $D shell cat /sdcard/ui.xml; }
case $1 in
  tap)
    for _ in $(seq 1 20); do
      xy=$(dump | python3 -c "
import re,sys
x=sys.stdin.read(); want=sys.argv[1]
for n in re.finditer(r'<node [^>]*>', x):
  a=n.group(0)
  t=re.search(r' text=\"([^\"]*)\"',a).group(1); d=re.search(r'content-desc=\"([^\"]*)\"',a).group(1)
  if want in (t,d):
    b=list(map(int,re.findall(r'\d+',re.search(r'bounds=\"([^\"]*)\"',a).group(1))))
    print((b[0]+b[2])//2,(b[1]+b[3])//2); break
" "$2")
      [ -n "$xy" ] && { adb -s $D shell input tap $xy; echo "tapped $2 at $xy"; exit 0; }
      sleep 1
    done
    echo "not found: $2"; exit 1 ;;
  shot) adb -s $D exec-out screencap -p > $S/$2.png; echo $S/$2.png ;;
  dump) dump | python3 -c "
import re,sys
for n in re.finditer(r'<node [^>]*>', sys.stdin.read()):
  a=n.group(0); t=re.search(r' text=\"([^\"]*)\"',a).group(1); d=re.search(r'content-desc=\"([^\"]*)\"',a).group(1)
  if t or d: print(repr(t), repr(d))" ;;
  type) adb -s $D shell input text "$(echo "$2" | sed 's/ /%s/g')" ;;
  key) adb -s $D shell input keyevent $2 ;;
esac
