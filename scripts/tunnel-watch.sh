#!/usr/bin/env bash
# localtunnel's free relay drops connections after a while and the `lt` CLI
# does not reconnect on its own — it just exits. This restarts it whenever
# that happens, so `make tunnel` stays up instead of going dark.
#
# Deliberately simple: an earlier version of this also tried to actively
# detect and fight for a specific subdomain name (kill + retry if the relay
# handed back a different one). That logic had a bug that let a stuck
# attempt hang indefinitely with no retry at all — worse than not having the
# feature. This version does the one thing that matters reliably: if the
# process dies, start it again. Whatever URL it gets is logged every time,
# which is the thing to check if the fixed name doesn't respond.
#
# Usage: tunnel-watch.sh <port> <subdomain> <logfile>

port="$1"
subdomain="$2"
logfile="$3"
retry_delay=5

if [ -z "$port" ] || [ -z "$subdomain" ] || [ -z "$logfile" ]; then
  echo "usage: tunnel-watch.sh <port> <subdomain> <logfile>" >&2
  exit 1
fi

while true; do
  echo "[$(date '+%H:%M:%S')] starting: localtunnel --port $port --subdomain $subdomain" >> "$logfile"
  npx --yes localtunnel --port "$port" --subdomain "$subdomain" >> "$logfile" 2>&1
  echo "[$(date '+%H:%M:%S')] localtunnel exited — retrying in ${retry_delay}s..." >> "$logfile"
  sleep "$retry_delay"
done
