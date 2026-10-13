#!/usr/bin/env bash
# Cloudflare "quick tunnel" — no account needed (unlike ngrok's custom
# domains), and runs on Cloudflare's real edge network rather than a single
# community-run relay, so it should hold up under normal use where
# localtunnel's free tier has not. Trade-off: no custom subdomain — you get
# a random <words>.trycloudflare.com URL each time, printed to this logfile.
#
# Usage: cf-tunnel-watch.sh <port> <logfile>

port="$1"
logfile="$2"
retry_delay=5

if [ -z "$port" ] || [ -z "$logfile" ]; then
  echo "usage: cf-tunnel-watch.sh <port> <logfile>" >&2
  exit 1
fi

while true; do
  echo "[$(date '+%H:%M:%S')] starting: cloudflared tunnel --url http://localhost:$port" >> "$logfile"
  cloudflared tunnel --url "http://localhost:$port" >> "$logfile" 2>&1
  echo "[$(date '+%H:%M:%S')] cloudflared exited — retrying in ${retry_delay}s..." >> "$logfile"
  sleep "$retry_delay"
done
