#!/bin/bash
cd "$(dirname "$0")" || exit 1
if [[ "$(pwd)" == /Volumes/* ]]; then
  echo "Copying JARVIS onto your Mac (one moment)..."
  mkdir -p "$HOME/JARVIS" || exit 1
  [ -f "$HOME/JARVIS/.env" ] && cp "$HOME/JARVIS/.env" "$HOME/JARVIS/.env.mine"
  cp -R ./. "$HOME/JARVIS/" && cd "$HOME/JARVIS" || exit 1
  [ -f .env.mine ] && mv .env.mine .env
fi
# an older JARVIS still running would just show itself again, so stop it and its window first
if pkill -f "jarvis[.]py" 2>/dev/null; then echo "Closing the old JARVIS..."; fi
pkill -f "user-data-dir=.*app-profile" 2>/dev/null
sleep 2
if [ ! -x "python/bin/python3" ]; then
  echo "Getting ready (first time only)..."
  tar -xzf python-mac.tar.gz
fi
PY="./python/bin/python3"
if ! "$PY" -c "import ssl, json" >/dev/null 2>&1; then
  echo "Python inside this folder would not start. Take a photo of this window."
  "$PY" -c "import ssl"
  echo "Mac: $(sw_vers -productVersion) $(uname -m)"
  read -r -p "Press Return to close."
  exit 1
fi
[ -f /etc/ssl/cert.pem ] && export SSL_CERT_FILE=/etc/ssl/cert.pem
nohup "$PY" jarvis.py --background >/dev/null 2>&1 &
sleep 6
if curl -s -m 3 http://127.0.0.1:8765/api/status | grep -q jarvis; then
  echo "JARVIS is running. There is now a JARVIS icon on your desktop."
  echo "You can close this window."
else
  echo "JARVIS did not start. Take a photo of this window."
  tail -n 25 jarvis.log
fi

echo
read -r -p "Finished. Press Return to close."
