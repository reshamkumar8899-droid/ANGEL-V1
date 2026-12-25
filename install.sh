#!/bin/sh
# Installs or updates Angel on a Mac or on Linux:
#   curl -fsSL https://raw.githubusercontent.com/reshamkumar8899-droid/ANGEL-V1/master/install.sh | sh
# Everything of hers goes in one folder. Options: ANGEL_HOME=another folder, ANGEL_BRAIN=yes or no (skips the question).

install_angel() {
  set -u
  repo=https://github.com/reshamkumar8899-droid/ANGEL-V1
  folder=${ANGEL_HOME:-$HOME/.angel}
  say() { printf '  \033[36m%s\033[0m\n' "$1"; }
  stop() { printf '\n  \033[33m%s\033[0m\n\n' "$1"; exit 1; }
  ask() {                                   # the script itself comes in through the pipe, so the answer comes from the keyboard
    answer=
    if (: </dev/tty) 2>/dev/null; then printf '  %s ' "$1" >/dev/tty; read -r answer </dev/tty || answer=n; else answer=n; fi
  }

  printf '\n  \033[35mA.N.G.E.L\033[0m\n\n'
  case "$(uname -s)" in
    Darwin) mac=yes ;;
    Linux) mac= ;;
    *) stop "Angel works on Windows, Mac and Linux." ;;
  esac
  case "$(uname -m)" in x86_64|amd64|arm64|aarch64) ;; *) stop "Angel needs a 64-bit computer." ;; esac
  [ "$(id -u)" != 0 ] || stop "Run this as yourself, without sudo."
  [ ! -e "$folder/.git" ] || stop "$folder is a developer copy (git). Set ANGEL_HOME to another folder."
  if [ -d "$folder" ] && [ -n "$(ls -A "$folder")" ] && [ ! -f "$folder/angel.py" ]; then
    stop "$folder already has other files in it. Set ANGEL_HOME to an empty folder."
  fi
  if pgrep -f "^\.venv/bin/python angel\.py" >/dev/null 2>&1; then
    stop 'Angel is open. Right-click her, choose "Close Angel", then run this again.'
  fi

  say "Downloading Angel..."
  temp=$(mktemp -d) || stop "There is no room for the download."
  trap 'rm -rf "$temp"' EXIT
  curl -fsSL "$repo/archive/${ANGEL_REF:-refs/heads/master}.tar.gz" -o "$temp/angel.tar.gz" || stop "The download did not work. Check your internet and run this again."
  mkdir "$temp/new" && tar -xzf "$temp/angel.tar.gz" -C "$temp/new" --strip-components 1 && [ -f "$temp/new/angel.py" ] ||
    stop "The download was not complete. Run this again."
  # Settings (.env), chats and her apps are not in the download, so an update keeps them.
  mkdir -p "$folder" && cp -R "$temp/new/." "$folder/" || stop "I could not write to $folder."
  chmod +x "$folder/ANGEL.sh"

  if [ -z "$mac" ] && ! { PATH="$PATH:/sbin:/usr/sbin" ldconfig -p 2>/dev/null | grep -q libportaudio; }; then
    say "She needs one small Linux package to hear you (PortAudio). Linux may ask for your password."
    if command -v apt-get >/dev/null; then sudo apt-get install -y -q libportaudio2 >/dev/null 2>&1 || { sudo apt-get update -q && sudo apt-get install -y -q libportaudio2; } >/dev/null
    elif command -v dnf >/dev/null; then sudo dnf install -y -q portaudio
    elif command -v pacman >/dev/null; then sudo pacman -S --noconfirm --needed portaudio
    elif command -v zypper >/dev/null; then sudo zypper -n install libportaudio2
    fi || say "That did not work. She can still talk, and you can type to her."
  fi

  if [ -z "$mac" ] && [ ! -e /usr/libexec/at-spi-bus-launcher ] && [ ! -e /usr/lib/at-spi-bus-launcher ] && [ ! -e /usr/lib/at-spi2-core/at-spi-bus-launcher ] && [ ! -e /usr/libexec/at-spi2/at-spi-bus-launcher ]; then
    say "To see buttons and text boxes she needs one more small Linux package (at-spi2-core)."
    if command -v apt-get >/dev/null; then sudo apt-get install -y -q at-spi2-core >/dev/null
    elif command -v dnf >/dev/null; then sudo dnf install -y -q at-spi2-core
    elif command -v pacman >/dev/null; then sudo pacman -S --noconfirm --needed at-spi2-core
    elif command -v zypper >/dev/null; then sudo zypper -n install at-spi2-core
    fi || say "That did not work. Everything except using the mouse for you still works."
  fi

  say "Setting her up. The first time takes a few minutes..."
  sh "$folder/ANGEL.sh" setup </dev/null || stop "Setup did not finish. Check your internet and run this again."

  if [ -z "$mac" ] && ! (cd "$folder" && .venv/bin/python desk.py boxed); then
    say "To run her desktop window safely, Linux wants your permission once (your password)."
    box="$folder/overlay/node_modules/electron/dist/chrome-sandbox"
    { sudo chown root:root "$box" && sudo chmod 4755 "$box"; } || say "Without it she opens in your browser."
  fi

  if [ -n "$mac" ]; then
    mkdir -p "$HOME/Desktop"
    printf '#!/bin/sh\nexec sh "%s/ANGEL.sh"\n' "$folder" >"$HOME/Desktop/Angel.command"
    chmod +x "$HOME/Desktop/Angel.command"
  else
    menu="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
    mkdir -p "$menu"
    printf '[Desktop Entry]\nType=Application\nName=Angel\nComment=Your desktop companion\nExec=sh "%s/ANGEL.sh"\nIcon=face-smile\nTerminal=false\nCategories=Utility;\n' "$folder" >"$menu/angel.desktop"
    chmod +x "$menu/angel.desktop"
    desk=$(xdg-user-dir DESKTOP 2>/dev/null) || desk="$HOME/Desktop"
    if [ -d "$desk" ] && [ "$desk" != "$HOME" ]; then
      cp "$menu/angel.desktop" "$desk/" && gio set "$desk/angel.desktop" metadata::trusted true 2>/dev/null
    fi
  fi

  if [ ! -e "$HOME/.ollama/models/manifests/registry.ollama.ai/library/gemma3/4b" ]; then
    answer=${ANGEL_BRAIN:-}
    [ -n "$answer" ] || ask "Give her a free brain too, so she can chat? About 4 GB to download. (Y/n)"
    case "$answer" in
      [nN]*) ;;
      *) command -v ollama >/dev/null || { say "Installing Ollama. It may ask for your password."; curl -fsSL https://ollama.com/install.sh | sh; }
         say "Downloading her brain. You can keep using your computer..."
         { ollama list >/dev/null 2>&1 || { nohup ollama serve >/dev/null 2>&1 & sleep 5; }; ollama pull gemma3:4b; } ||
           say "Her brain did not download. Run this again later to finish it." ;;      # she works without it
    esac
  fi

  if [ -n "$mac" ]; then printf '\n  \033[32mDone! Next time, open Angel on your desktop.\033[0m\n\n'
  else printf '\n  \033[32mDone! Next time, open Angel from your app menu.\033[0m\n\n'; fi
  if [ -z "${ANGEL_NO_START:-}" ]; then
    if [ -n "$mac" ]; then open "$HOME/Desktop/Angel.command"
    else (nohup sh "$folder/ANGEL.sh" >/dev/null 2>&1 &); fi
  fi
}

install_angel          # the last line: a download that stops halfway does nothing
