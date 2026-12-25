#!/bin/sh
# Removes Angel from a Mac or from Linux: sh ~/.angel/uninstall.sh
# --quiet asks nothing and keeps chats and settings. --everything deletes those too.

remove_angel() {
  set -u
  folder=$(cd "$(dirname "$0")" && pwd -P) || exit 1
  home=$(cd "${HOME:?}" && pwd -P) || exit 1
  case "$folder" in ''|/|"$home") echo "This isn't an installed Angel, so I don't touch it."; exit 1 ;; esac
  quiet= everything=
  for a in "$@"; do case "$a" in --quiet) quiet=yes ;; --everything) everything=yes ;; esac; done
  ask() { printf '  %s ' "$1"; read -r answer || answer=; }
  if [ -e "$folder/.git" ] || [ ! -f "$folder/angel.py" ]; then echo "This isn't an installed Angel, so I don't touch it: $folder"; exit 1; fi
  if [ -z "$quiet" ]; then
    ask "Do you want to remove Angel from this computer? (y/N)"
    case "$answer" in [yYjJ]*) ;; *) echo "  She stays."; exit 0 ;; esac
    if [ -z "$everything" ]; then
      ask "Should your chats, reminders and settings stay, in case she comes back? (Y/n)"
      case "$answer" in [nN]*) everything=yes ;; esac
    fi
  fi
  [ ! -x "$folder/.venv/bin/python" ] || "$folder/.venv/bin/python" "$folder/starting.py" close 2>/dev/null
  cd / || exit 1                            # a folder that somebody is in is hard to remove

  # Her places in the system, but only those that open this Angel
  mine() { [ -f "$1" ] && grep -qF "$folder/" "$1" 2>/dev/null; }
  if [ "$(uname)" = Darwin ]; then
    app="${home:?}/Applications/Angel.app" id=io.github.angel-desktop
    rm -f "${home:?}/Library/LaunchAgents/io.github.angel-desktop.plist"
    [ ! -L "$home/Desktop/Angel.app" ] || rm -f "${home:?}/Desktop/Angel.app"
    ! mine "$home/Desktop/Angel.command" || rm -f "${home:?}/Desktop/Angel.command"
    if [ -f "$app/Contents/Resources/made.txt" ]; then rm -rf "${home:?}/Applications/Angel.app"; tccutil reset All $id >/dev/null 2>&1; fi
    rm -rf "${home:?}/Library/Application Support/angel-overlay"
  else
    desk=$(xdg-user-dir DESKTOP 2>/dev/null) || desk="$home/Desktop"
    for f in "${XDG_DATA_HOME:-$home/.local/share}/applications/angel.desktop" "${XDG_CONFIG_HOME:-$home/.config}/autostart/angel.desktop" "$desk/angel.desktop"; do
      ! mine "$f" || rm -f "${f:?}"
    done
    rm -rf "${XDG_CONFIG_HOME:-${home:?}/.config}/angel-overlay"
  fi
  rm -rf "${TMPDIR:-/tmp}/angel_voice"

  # Her files are in FILES.txt. Everything else in the folder was made while she ran, or belongs to the user.
  sum() { { sha256sum "$1" 2>/dev/null || shasum -a 256 "$1"; } | cut -c1-64; }
  vrm="$folder/web/angel.vrm"
  own_avatar=; [ ! -f "$vrm" ] || [ ! -f "$folder/FILES.txt" ] || grep -q "^$(sum "$vrm")  web/angel.vrm$" "$folder/FILES.txt" || own_avatar=yes
  if [ -f "$folder/FILES.txt" ]; then
    while IFS= read -r line; do
      name=${line#*  }
      case "$name" in ''|/*|../*|*/../*|*/..) continue ;; web/angel.vrm) [ -z "$own_avatar" ] || continue ;; esac
      rm -f "${folder:?}/${name:?}"
    done <"$folder/FILES.txt"
  fi
  for made in .venv .uv .update overlay/node_modules .pytest_cache angel.log angel.old.log FILES.txt; do rm -rf "${folder:?}/${made:?}"; done
  find "${folder:?}" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null
  [ -z "$everything" ] || rm -f "${folder:?}/.env" "${folder:?}/.env.new" "${folder:?}/my_languages.json" "${folder:?}"/angel_memory.db*
  find "${folder:?}" -depth -type d -exec rmdir {} \; 2>/dev/null

  echo; echo "  Angel is gone. Bye bye!"
  if [ -d "$folder" ]; then echo; echo "  These files are yours, so I left them in $folder:"; ls -A "$folder" | sed 's/^/    /'; fi
  echo; echo "  What stays, because other programs may use it: Ollama and its AI, the speech model in ~/.cache/huggingface,"
  echo "  and the \"Angel apps\" folder with the programs she made for you."; echo
}

remove_angel "$@"; exit 0      # in one piece, because this file goes too
