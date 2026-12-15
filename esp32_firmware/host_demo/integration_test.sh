#!/usr/bin/env bash
# integration_test.sh - Kiem thu tich hop tren laptop: aq_sim + Mosquitto that + curl.
# Dung: host_demo/integration_test.sh [thu_muc_log]
set -u
SIM=${SIM:-/tmp/aq_host_build/aq_sim}
D=${1:-/tmp/aq_it}; mkdir -p "$D"
# Broker: Mosquitto that tren 127.0.0.1:1883 (dich vu he thong). Thiet bi noi qua
# proxy :18830 -> kill proxy = "broker tat" ma khong phai dung dich vu he thong.
HP=18080; BP=18830; RP=${BROKER_PORT:-1883}
HERE="$(cd "$(dirname "$0")" && pwd)"
mosquitto_pub -p $RP -r -n -t aq/config/profile; mosquitto_pub -p $RP -r -n -t aq/sys/airguard-e9
python3 "$HERE/tcp_proxy.py" $BP $RP & MQ=$!; sleep 0.5
mosquitto_sub -p $RP -v -t 'aq/sys/#' -t 'aq/config/#' > "$D/sub.log" 2>&1 & SUB=$!
"$SIM" -p $HP -t 300 -m 127.0.0.1:$BP -r "$HERE/../components/aq_net/web" > "$D/sim.log" 2>&1 & S=$!
sleep 3
PASS=0; FAIL=0
ok() { if [ "$1" = 1 ]; then PASS=$((PASS+1)); echo "DAT   $2"; else FAIL=$((FAIL+1)); echo "TRUOT $2"; fi; }
has() { case "$1" in *"$2"*) echo 1;; *) echo 0;; esac; }
code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

ok "$(has "$(curl -s localhost:$HP/api/health)" '"broker":true')" "health: ket noi broker"
ok "$(has "$(curl -s localhost:$HP/api/latest)" '"aq/sensor/raw":{')" "latest: co ban tin cam bien"
ok "$([ "$(code "localhost:$HP/api/history?metric=pm25&hours=1")" = 200 ] && echo 1 || echo 0)" "history hop le -> 200"
ok "$([ "$(code "localhost:$HP/api/history?metric=xx")" = 400 ] && echo 1 || echo 0)" "history metric sai -> 400"
ok "$([ "$(code "localhost:$HP/api/history?metric=pm25&hours=999")" = 400 ] && echo 1 || echo 0)" "history hours 999 -> 400"
ok "$([ "$(code "localhost:$HP/khong-co")" = 404 ] && echo 1 || echo 0)" "duong dan la -> 404"
ok "$([ "$(code -X POST -d '{"profile":"tre_em"}' localhost:$HP/api/profile)" = 200 ] && echo 1 || echo 0)" "POST profile tre_em -> 200"
ok "$([ "$(code -X POST -d '{"profile":"admin"}' localhost:$HP/api/profile)" = 400 ] && echo 1 || echo 0)" "POST profile admin -> 400"
sleep 1
ok "$(grep -c 'aq/config/profile .*tre_em' "$D/sub.log" | grep -qx 1 && echo 1 || echo 0)" "profile web -> broker dung 1 lan (khong vong lap)"
ok "$(has "$(grep 'UNCHANGED' "$D/sim.log")" 'aq/config/profile')" "ban doi lai tu broker bi chan (UNCHANGED)"
mosquitto_pub -p $RP -q 1 -r -t aq/config/profile -m '{"ts":1,"profile":"hen_suyen","source":"phone"}'; sleep 1
ok "$(has "$(curl -s localhost:$HP/api/profile)" '"profile":"hen_suyen"')" "profile tu broker -> web thay doi"
ok "$(has "$(curl -s localhost:$HP/api/anomalies)" '"cause":"nau_an"')" "su kien bat thuong co trong /api/anomalies"
ok "$([ "$(code -X POST -d '{"id":1,"correct":true}' localhost:$HP/api/anomalies/feedback)" = 200 ] && echo 1 || echo 0)" "feedback su kien -> 200"
kill $MQ; wait $MQ 2>/dev/null; sleep 1
ok "$(has "$(curl -s localhost:$HP/api/health)" '"broker":false')" "tat broker: web van tra loi, broker=false"
python3 "$HERE/tcp_proxy.py" $BP $RP & MQ=$!
sleep 8   # esp-mqtt/libmosquitto thu lai voi backoff
ok "$(has "$(curl -s localhost:$HP/api/health)" '"broker":true')" "bat lai broker: tu ket noi lai"
kill -9 $S; T0=$(date +%s)
for i in $(seq 1 60); do grep -q 'airguard-e9 {"status":"offline"}' "$D/sub.log" && break; sleep 1; done
T=$(( $(date +%s) - T0 ))
ok "$(grep -q 'airguard-e9 {"status":"offline"}' "$D/sub.log" && echo 1 || echo 0)" "kill -9: TCP dong -> broker phat Last Will sau ${T}s"
kill $SUB $MQ 2>/dev/null; wait 2>/dev/null
# don ban tin retain da tao trong luc thu
mosquitto_pub -p $RP -r -n -t aq/config/profile; mosquitto_pub -p $RP -r -n -t aq/sys/airguard-e9
mosquitto_pub -p $RP -r -n -t aq/state; mosquitto_pub -p $RP -r -n -t aq/ota/status
echo "KET QUA: $PASS/$((PASS+FAIL)) dat"
