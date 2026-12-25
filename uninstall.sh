#!/bin/sh
# Removes Angel from a Mac or from Linux: sh ~/.angel/uninstall.sh
# --quiet asks nothing and keeps chats and settings. --everything deletes those too.
# It deletes the files in FILES.txt that nobody changed, what she made while she ran, and her places in the system. Nothing else, and it never follows a link.

remove_angel() {
  set -u
  folder=$(cd "$(dirname "$0")" && pwd -P) || exit 1
  home=$(cd "${HOME:?}" && pwd -P) || exit 1
  case "$folder" in ''|/|"$home"|"$(dirname "$home")") echo "This isn't a folder of her own, so I don't touch it: $folder"; exit 1 ;; esac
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
    start="$home/Library/LaunchAgents/io.github.angel-desktop.plist"
    if mine "$start" || { mine "$app/Contents/Resources/made.txt" && grep -qF "/Applications/Angel.app" "$start" 2>/dev/null; }; then rm -f "${start:?}"; fi
    if mine "$app/Contents/Resources/made.txt"; then
      [ ! -L "$home/Desktop/Angel.app" ] || rm -f "${home:?}/Desktop/Angel.app"
      rm -rf "${home:?}/Applications/Angel.app"; tccutil reset All $id >/dev/null 2>&1
    fi
    ! mine "$home/Desktop/Angel.command" || rm -f "${home:?}/Desktop/Angel.command"
    rm -rf "${home:?}/Library/Application Support/angel-overlay"
  else
    desk=$(xdg-user-dir DESKTOP 2>/dev/null) || desk="$home/Desktop"
    for f in "${XDG_DATA_HOME:-$home/.local/share}/applications/angel.desktop" "${XDG_CONFIG_HOME:-$home/.config}/autostart/angel.desktop" "$desk/angel.desktop"; do
      ! mine "$f" || rm -f "${f:?}"
    done
    rm -rf "${XDG_CONFIG_HOME:-${home:?}/.config}/angel-overlay"
  fi
  voice="${TMPDIR:-/tmp}/angel_voice"       # on Linux only from version 2: there /tmp belongs to everybody
  [ ! -O "$voice" ] || [ -L "$voice" ] || rm -rf "${voice:?}"
  [ "$(uname)" = Darwin ] || rm -rf "${home:?}/.cache/angel_voice"

  sum() { { sha256sum <"$1" 2>/dev/null || shasum -a 256 <"$1"; } | cut -c1-64; }
  linked() {                                # is a folder on the way to it only a link to another place?
    way=$1
    while :; do
      case "$way" in */*) way=${way%/*} ;; *) return 1 ;; esac
      [ ! -L "$folder/$way" ] || return 0
    done
  }
  outside() { case "/$1/" in *//*|*/../*|*/./*) return 0 ;; esac; linked "$1"; }
  if [ -f "$folder/FILES.txt" ]; then
    while IFS= read -r line; do             # first her files
      name=${line#*  }
      [ "$name" != "$line" ] && [ -f "$folder/$name" ] && ! outside "$name" || continue
      [ "$(sum "$folder/$name")" != "${line%%  *}" ] || rm -f "${folder:?}/${name:?}"
    done <"$folder/FILES.txt"
    for made in .venv .uv .update overlay/node_modules .pytest_cache; do linked "$made" || rm -rf "${folder:?}/${made:?}"; done
    while IFS= read -r line; do             # then the folders they were in, when nothing else is there
      name=${line#*  }
      [ "$name" != "$line" ] && ! outside "$name" || continue
      while :; do
        case "$name" in */*) name=${name%/*} ;; *) break ;; esac
        [ -d "$folder/$name" ] || continue
        rm -rf "${folder:?}/${name:?}/__pycache__"
        rmdir "${folder:?}/${name:?}" 2>/dev/null || break
      done
    done <"$folder/FILES.txt"
  fi
  for made in .venv .uv .update overlay/node_modules .pytest_cache __pycache__ angel.log angel.old.log FILES.txt; do linked "$made" || rm -rf "${folder:?}/${made:?}"; done
  [ -z "$everything" ] || rm -f "${folder:?}/.env" "${folder:?}/.env.new" "${folder:?}/my_languages.json" "${folder:?}"/angel_memory.db*
  for d in avatars overlay; do [ -L "$folder/$d" ] || rmdir "${folder:?}/$d" 2>/dev/null; done
  rmdir "${folder:?}" 2>/dev/null

  echo; echo "  Angel is gone. Bye bye!"
  if [ -d "$folder" ]; then echo; echo "  These files are yours, so I left them in $folder:"; ls -A "$folder" | sed 's/^/    /'; fi
  echo; echo "  What stays, because other programs may use it: Ollama and its AI, the speech model in ~/.cache/huggingface,"
  echo "  and the \"Angel apps\" folder with the programs she made for you."; echo
}

remove_angel "$@"; exit 0      # in one piece, because this file goes too
