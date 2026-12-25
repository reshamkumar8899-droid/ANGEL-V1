#!/bin/sh
# Starts Angel on a Mac or on Linux. The first time it sets her up. "sh ANGEL.sh window" opens her in a browser window.
# settings, restart and close are for the Angel who is open already.
cd "$(dirname "$0")" || exit 1
py=.venv/bin/python
if [ "$(uname)" = Darwin ]; then            # an app gets a very short list of folders with programs
  PATH="$PATH:/usr/local/bin:/opt/homebrew/bin"; export PATH
  [ -n "${LANG:-}" ] || { LANG=en_US.UTF-8; export LANG; }
fi

tell() {                                      # started from a menu there is no terminal to read this in
  echo "$1"
  [ -t 1 ] || [ "$2" = setup ] || [ ! -x "$py" ] || "$py" -c 'import starting, sys; starting.tell(sys.argv[1])' "$1" 2>/dev/null
}

# An update that was cut off by a power failure: the old version first.
[ -d .update/backup ] && "$py" update.py mend
if ! { [ -f .venv/installed.txt ] && [ "$(cat requirements.txt)" = "$(cat .venv/installed.txt)" ] && "$py" -c "" 2>/dev/null; }; then
  case "${1:-}" in close|settings|restart) exit 0 ;; esac
  echo "Setting up Angel. This happens only once and takes a few minutes."
  failed() { tell "Setup did not finish. Check your internet, then try again." "$1"; exit 1; }
  # uv brings her own Python, only for her. Nothing on this computer changes.
  UV_PYTHON_INSTALL_DIR="$PWD/.uv/python"; UV_CACHE_DIR="$PWD/.uv/cache"; UV_HTTP_TIMEOUT=120; export UV_PYTHON_INSTALL_DIR UV_CACHE_DIR UV_HTTP_TIMEOUT
  [ -x .uv/uv ] || curl -LsSf --retry 4 https://astral.sh/uv/install.sh | UV_UNMANAGED_INSTALL="$PWD/.uv" sh >/dev/null 2>&1
  [ -x .uv/uv ] || failed "$1"
  "$py" -c "" 2>/dev/null || .uv/uv venv -q --clear --managed-python --python 3.12 .venv || failed "$1"
  echo "Step 1 of 2: her voice, her ears and her hands (about 250 MB)..."
  .uv/uv pip install -q --python "$py" -r requirements.txt || .uv/uv pip install -q --python "$py" -r requirements.txt || failed "$1"
  # Optional: smoother audio. A Mac has its own player.
  [ "$(uname)" = Darwin ] || .uv/uv pip install -q --python "$py" --only-binary :all: pygame 2>/dev/null || echo "Using the audio player of this computer instead."
  [ -f .env ] || cp .env.example .env
  rm -rf .uv/cache
  cp requirements.txt .venv/installed.txt
fi

case "${1:-}" in
  window|close|settings|restart) ;;
  *) "$py" desk.py electron || echo "Her desktop window did not download. For now she opens in your browser." ;;
esac
[ "${1:-}" = setup ] && exit 0
exec "$py" angel.py "$@"
