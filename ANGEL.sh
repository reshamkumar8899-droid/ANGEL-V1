#!/bin/sh
# Starts Angel on a Mac or on Linux. The first time it sets her up. "sh ANGEL.sh window" opens her in a browser window.
cd "$(dirname "$0")" || exit 1
py=.venv/bin/python

if ! { [ -f .venv/installed.txt ] && cmp -s requirements.txt .venv/installed.txt && "$py" -c "" 2>/dev/null; }; then
  echo "Setting up Angel. This happens only once and takes a few minutes."
  failed() { echo; echo "Setup did not finish. Check your internet, then try again."; exit 1; }
  # uv brings her own Python, only for her. Nothing on this computer changes.
  UV_PYTHON_INSTALL_DIR="$PWD/.uv/python"; UV_CACHE_DIR="$PWD/.uv/cache"; export UV_PYTHON_INSTALL_DIR UV_CACHE_DIR
  [ -x .uv/uv ] || curl -LsSf https://astral.sh/uv/install.sh | UV_UNMANAGED_INSTALL="$PWD/.uv" sh >/dev/null 2>&1
  [ -x .uv/uv ] || failed
  "$py" -c "" 2>/dev/null || .uv/uv venv -q --clear --managed-python --python 3.12 .venv || failed
  .uv/uv pip install -q --python "$py" -r requirements.txt || failed
  # Optional: smoother audio. A Mac has its own player.
  [ "$(uname)" = Darwin ] || .uv/uv pip install -q --python "$py" --only-binary :all: pygame 2>/dev/null || echo "Using the audio player of this computer instead."
  [ -f .env ] || cp .env.example .env
  rm -rf .uv/cache
  cp requirements.txt .venv/installed.txt
fi

if [ "$1" != window ]; then
  "$py" desk.py electron || echo "Her desktop window did not download. For now she opens in your browser."
fi
[ "$1" = setup ] && exit 0
exec "$py" angel.py "$@"
