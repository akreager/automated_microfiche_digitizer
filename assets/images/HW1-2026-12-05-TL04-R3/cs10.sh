#!/bin/sh
# As run in TL-MFDIG-04 R3. The jog client's output went to the agent's scratch folder.
# One CS-10 stop on HW1. Usage: cs10.sh A|B
# A: SIGKILL the jogging client 1.5 s in. B: motion.stop from a second client 1.5 s in.
# Then time the next motion.position. It does not rehome.
cd /home/allen/Documents/mfdig/repo || exit 1
CLI="python3 capture-node/tools/mfdig-cli.py --host 192.168.0.150 --timeout 60"
$CLI call motion.position
echo "jog start $(date -u +%T.%3N)"
$CLI call motion.jog axis=Z distance=5 feed=60 > /tmp/claude-1000/s/539311158676/scratchpad/jog.out 2>&1 &
pid=$!
sleep 1.5
if [ "$1" = A ]; then
  echo "kill $(date -u +%T.%3N)"
  kill -9 "$pid"
else
  echo "stop $(date -u +%T.%3N)"
  $CLI call motion.stop
fi
wait "$pid"
echo "jog client exit $? at $(date -u +%T.%3N):"
cat /tmp/claude-1000/s/539311158676/scratchpad/jog.out
sleep 2
echo "position $(date -u +%T.%3N)"
$CLI call motion.position
echo "done $(date -u +%T.%3N)"
