#!/bin/bash
cd "$(dirname "$0")" || exit 1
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
"$PY" desktop.py install
echo
read -r -p "Finished. Press Return to close."
