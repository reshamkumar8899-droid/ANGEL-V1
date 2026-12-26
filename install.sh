#!/bin/sh
# Installs or updates Angel on a Mac or on Linux:
#   curl -fsSL https://raw.githubusercontent.com/reshamkumar8899-droid/ANGEL-V1/master/install.sh | sh
# Everything of hers goes in one folder. Options: ANGEL_HOME=another folder, ANGEL_BRAIN=yes or no (skips the question).

install_angel() {
  set -u
  repo=https://github.com/reshamkumar8899-droid/ANGEL-V1
  folder=${ANGEL_HOME:-$HOME/.angel}
  case "$folder" in /*) ;; *) folder="$PWD/$folder" ;; esac
  while [ "$folder" != "${folder%/}" ]; do folder=${folder%/}; done
  say() { printf '  \033[36m%s\033[0m\n' "$1"; }
  stop() { printf '\n  \033[33m%s\033[0m\n\n' "$1"; exit 1; }
  ask() {                                   # the script itself comes in through the pipe, so the answer comes from the keyboard
    answer=
    if (: </dev/tty) 2>/dev/null; then printf '  %s ' "$1" >/dev/tty; read -r answer </dev/tty || answer=n; else answer=n; fi
  }
  get() {                                   # a broken download goes on where it stopped. 1: there is no such file
    for turn in 1 2 3 4 5; do
      curl -fsSL --connect-timeout 20 --speed-limit 200 --speed-time 60 -C - "$1" -o "$2" 2>/dev/null && return 0
      code=$?
      [ $code != 22 ] || return 1
      [ $turn != 1 ] || say "The internet was gone for a moment. Trying again..."
      sleep $((turn * 3))
    done
    stop "The download did not work. Check your internet and run this again."
  }
  sum() { { sha256sum <"$1" 2>/dev/null || shasum -a 256 <"$1"; } | cut -c1-64; }
  put_first() {                             # the same as "update.py put", for the time before she has a Python
    list="$folder/FILES.txt" known=
    if [ -f "$list" ] || [ ! -f "$folder/angel.py" ]; then known=yes; fi
    (cd "$temp/new" && find . -type d) | while IFS= read -r n; do [ ! -L "$folder/$n" ] || exit 1; done || return 1
    (cd "$temp/new" && find . -type f) >"$temp/names" || return 1
    while IFS= read -r n; do
      n=${n#./} to="$folder/${n#./}"
      if [ -f "$to" ]; then
        now=$(sum "$to") was=
        [ ! -f "$list" ] || was=$(awk -v n="$n" 'substr($0, 67) == n { print substr($0, 1, 64) }' "$list")
        if [ "$now" != "$was" ] && [ "$now" != "$(sum "$temp/new/$n")" ]; then
          if [ "$n" = web/angel.vrm ]; then [ "$now" = 0b50573d2d054d98c0a6fc5a5ce872e1b2c8bff8718476ff72a9a68c48674fd8 ] || continue      # the user's own avatar stays
          elif [ -n "$known" ]; then
            spare="$to.yours" i=1
            while [ -e "$spare" ] && [ "$(sum "$spare")" != "$now" ]; do i=$((i + 1)); spare="$to.yours$i"; done
            cp -p "$to" "$spare" || return 1
          fi
        fi
      fi
      mkdir -p "$(dirname "$to")" && cp "$temp/new/$n" "$to.new~" && mv -f "$to.new~" "$to" || return 1
    done <"$temp/names"
  }
  refused=
  may() {                                   # who doesn't give the password once isn't asked for every little thing again
    [ -z "$refused" ] && command -v sudo >/dev/null && { sudo -n true 2>/dev/null || sudo -v; } && return 0
    refused=yes; return 1
  }
  bring() {                                 # bring <apt names> <dnf names> <pacman names> <zypper names>
    may || return 1
    if command -v apt-get >/dev/null; then
      ! pgrep -x "apt|apt-get|dpkg|unattended-upgr" >/dev/null 2>&1 || say "Linux is installing something else right now. I wait until it is done, 3 minutes at most."
      set -- "$1" "-o DPkg::Lock::Timeout=180"
      sudo apt-get install -y -q $2 $1 >/dev/null 2>&1 || { sudo apt-get update -q && sudo apt-get install -y -q $2 $1; } >/dev/null
    elif command -v dnf >/dev/null; then sudo dnf install -y -q $2 >/dev/null
    elif command -v pacman >/dev/null; then sudo pacman -S --noconfirm --needed $3 >/dev/null
    elif command -v zypper >/dev/null; then sudo zypper -n install $4 >/dev/null
    else return 1; fi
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
  # A folder of her own: not a whole disk, and not one that the system or the user needs for other things
  real=$(cd "$folder/" 2>/dev/null && pwd -P) || real=$folder
  case "$real" in
    ''|/|/home|/Users|/Applications|/bin|/boot|/dev|/etc|/lib|/lib64|/mnt|/media|/opt|/root|/run|/sbin|/srv|/tmp|/usr|/usr/*|/var|/Volumes|/Library|/System|/System/*|"$(cd "$HOME" && pwd -P)") taken=yes ;;
    *) taken= ;;
  esac
  for d in Desktop Documents Downloads Music Pictures Videos Movies Applications Library .config .local .local/share .cache; do [ "$folder" != "$HOME/$d" ] || taken=yes; done
  [ -z "$taken" ] || stop "Angel needs a folder of her own. Set ANGEL_HOME to a new folder, for example ${folder}/angel"
  # Whatever isn't from an earlier Angel belongs to the user or to another program
  if [ "$folder" != "$HOME/.angel" ] && [ -d "$folder" ] && [ ! -f "$folder/angel.py" ] && [ ! -f "$folder/angel_memory.db" ] &&
     ls -A "$folder" | grep -qvxE '\.env(\.new|\.example)?|avatars|my_languages\.json|angel(\.old)?\.log|\.venv|\.uv|\.update|overlay'; then
    stop "$folder already has other files in it. Set ANGEL_HOME to an empty folder."
  fi
  py="$folder/.venv/bin/python"
  first=yes; [ ! -f "$folder/angel.py" ] || first=
  if [ -n "$first" ]; then
    room=$(df -Pk "$HOME" 2>/dev/null | awk 'NR == 2 { print $4 }')
    [ "${room:-9999999}" -gt 2600000 ] || stop "Angel needs about 2.5 GB of free room. Make some room, then run this again."
  fi

  say "Downloading Angel..."
  temp=$(mktemp -d) || stop "There is no room for the download."
  trap 'rm -rf "${temp:?}"' EXIT
  file="$temp/angel.tar.gz"
  if [ -n "${ANGEL_ZIP:-}" ]; then cp "$ANGEL_ZIP" "$file" || stop "$ANGEL_ZIP isn't there."
  elif [ -n "${ANGEL_REF:-}" ]; then get "$repo/archive/$ANGEL_REF.tar.gz" "$file" || stop "There is no such version."
  elif get "$repo/releases/latest/download/angel.tar.gz" "$file"; then
    have=$(sum "$file")
    { get "$repo/releases/latest/download/SHA256SUMS.txt" "$temp/sums" && grep -q "^$have [ *]angel.tar.gz" "$temp/sums"; } || stop "The download was damaged. Run this again."
  else get "$repo/archive/refs/heads/master.tar.gz" "$temp/master.tar.gz" || stop "The download did not work. Run this again later."
    file="$temp/master.tar.gz"
  fi
  mkdir "$temp/new" && tar -xzf "$file" -C "$temp/new" --strip-components 1 2>/dev/null && [ -f "$temp/new/angel.py" ] ||
    stop "The download was not complete. Run this again."

  if [ -x "$py" ] && [ -f "$folder/starting.py" ]; then "$py" "$folder/starting.py" close || stop 'Angel is still open. Right-click her, choose "Close Angel", then run this again.'; fi
  if pgrep -f "^\.venv/bin/python angel\.py" >/dev/null 2>&1; then
    stop 'Angel is open. Right-click her, choose "Close Angel", then run this again.'
  fi
  # Settings, chats, her apps and files the user added are left alone.
  mkdir -p "$folder" || stop "I could not write to $folder."
  if "$py" -c "" 2>/dev/null; then "$py" "$temp/new/update.py" put "$temp/new" "$folder"; else put_first; fi || stop "I could not write to $folder."
  chmod +x "$folder/ANGEL.sh"

  if [ -z "$mac" ] && ! { PATH="$PATH:/sbin:/usr/sbin" ldconfig -p 2>/dev/null | grep -q libportaudio; }; then
    say "She needs one small Linux package to hear you (PortAudio). Linux may ask for your password."
    bring libportaudio2 portaudio portaudio libportaudio2 || say "That did not work. She can still talk, and you can type to her."
  fi

  if [ -z "$mac" ] && [ ! -e /usr/libexec/at-spi-bus-launcher ] && [ ! -e /usr/lib/at-spi-bus-launcher ] && [ ! -e /usr/lib/at-spi2-core/at-spi-bus-launcher ] && [ ! -e /usr/libexec/at-spi2/at-spi-bus-launcher ]; then
    say "To see buttons and text boxes she needs one more small Linux package (at-spi2-core)."
    bring at-spi2-core at-spi2-core at-spi2-core at-spi2-core || say "That did not work. Everything except using the mouse for you still works."
  fi

  if [ -z "$mac" ]; then                    # none of these may stop the installation: she says it herself when something is missing
    if [ "${XDG_SESSION_TYPE:-}" = wayland ]; then clip=wl-clipboard; tool=wl-copy; else clip=xclip; tool=xclip; fi
    if ! command -v $tool >/dev/null; then
      say "To read and fill your clipboard she needs $clip."
      bring $clip $clip $clip $clip 2>/dev/null || say "That did not work. Everything except the clipboard still works."
    fi
    if ! command -v fc-list >/dev/null || [ -z "$(fc-list :lang=hi)" ] || [ -z "$(fc-list :lang=ur)" ]; then
      say "To show Hindi, Urdu and Arabic letters she needs the Noto fonts."
      { bring "fonts-noto-core fontconfig" "google-noto-sans-devanagari-fonts google-noto-sans-arabic-fonts fontconfig" "noto-fonts fontconfig" "google-noto-sans-devanagari-fonts google-noto-sans-arabic-fonts fontconfig" ||
        bring fonts-noto "google-noto-sans-devanagari-vf-fonts google-noto-sans-arabic-vf-fonts" noto-fonts "noto-sans-devanagari-fonts noto-sans-arabic-fonts"; } 2>/dev/null ||
        say "That did not work. Those letters can look like little boxes."
    fi
  fi

  if [ -n "$first" ]; then say "Setting her up. The first time this takes 3 to 10 minutes, longer with a slow internet."; else say "Setting her up..."; fi
  sh "$folder/ANGEL.sh" setup </dev/null || stop "Setup did not finish. Check your internet and run this again: it goes on where it stopped."
  "$py" "$temp/new/update.py" put "$temp/new" "$folder" || stop "I could not write to $folder."      # writes the list of her files

  if [ -z "$mac" ] && [ -x "$folder/overlay/node_modules/electron/dist/electron" ]; then
    if command -v ldd >/dev/null && ldd "$folder/overlay/node_modules/electron/dist/electron" 2>/dev/null | grep -q "not found"; then
      say "Her desktop window needs a few Linux packages that most desktops already have. Linux may ask for your password."
      { bring "libgtk-3-0t64 libnss3 libgbm1 libasound2t64" "gtk3 nss mesa-libgbm alsa-lib" "gtk3 nss alsa-lib mesa" "libgtk-3-0 mozilla-nss libgbm1 libasound2" ||
        bring "libgtk-3-0 libnss3 libgbm1 libasound2" "gtk3 nss mesa-libgbm alsa-lib" "gtk3 nss alsa-lib mesa" "gtk3 mozilla-nss libgbm1 alsa"; } 2>/dev/null || say "That did not work. She opens in your browser for now."
    fi
    if (cd "$folder" && "$py" desk.py boxed); then :
    elif [ "$folder" != "${folder#*[[:space:]]}" ]; then
      say "Your Linux can't show her desktop window from a folder with a space in its name. She opens in your browser."
    else
      say "To run her desktop window safely, Linux wants your permission once (your password)."
      box="$folder/overlay/node_modules/electron/dist/chrome-sandbox"
      { may && sudo chown root:root "$box" && sudo chmod 4755 "$box"; } || say "Without it she opens in your browser."
    fi
  fi

  "$py" "$folder/starting.py" settle || say "Her menu entry did not work. You can open her with: sh $folder/ANGEL.sh"

  if [ ! -e "$HOME/.ollama/models/manifests/registry.ollama.ai/library/gemma3/4b" ]; then
    answer=${ANGEL_BRAIN:-}
    [ -n "$answer" ] || ask "Give her a free brain too, so she can chat? About 5 GB to download. (Y/n)"
    case "$answer" in
      [nN]*) ;;
      *) command -v ollama >/dev/null || { say "Installing Ollama. It may ask for your password."; curl -fsSL https://ollama.com/install.sh | sh; }
         say "Downloading her brain. You can keep using your computer..."
         { ollama list >/dev/null 2>&1 || { nohup ollama serve >/dev/null 2>&1 & sleep 5; }; ollama pull gemma3:4b; } ||
           say "Her brain did not download. Run this again later to finish it." ;;      # she works without it
    esac
  fi

  app="$HOME/Applications/Angel.app"
  if [ -n "$mac" ]; then printf '\n  \033[32mDone! Next time, open Angel on your desktop or with Spotlight.\033[0m\n'
  else printf '\n  \033[32mDone! Next time, open Angel from your app menu.\033[0m\n'; fi
  printf '  To remove her: sh "%s/uninstall.sh"\n\n' "$folder"
  if [ -z "${ANGEL_NO_START:-}" ]; then
    if [ -n "$mac" ]; then if [ -f "$app/Contents/Resources/made.txt" ]; then open "$app"; else open "$HOME/Desktop/Angel.command"; fi
    else (nohup sh "$folder/ANGEL.sh" >/dev/null 2>&1 &); fi
  fi
}

install_angel          # the last line: a download that stops halfway does nothing
