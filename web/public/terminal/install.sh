#!/bin/sh
set -eu

site="${TIBERIUS_SITE:-https://tiberius.vercel.app}"
site="${site%/}"
case "$site" in
  https://*) ;;
  *) echo "TIBERIUS_SITE must start with https://" >&2; exit 1 ;;
esac

gold="$(printf '\033[33m')"; dim="$(printf '\033[2m')"; green="$(printf '\033[32m')"; reset="$(printf '\033[0m')"

fetch() {
  if command -v curl >/dev/null 2>&1; then curl -fsSL --proto '=https' --tlsv1.2 "$1" -o "$2"
  elif command -v wget >/dev/null 2>&1; then wget -q --https-only -O "$2" "$1"
  else echo "Install curl or wget first." >&2; exit 1
  fi
}

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  else shasum -a 256 "$1" | cut -d' ' -f1
  fi
}

printf '\n  %stiberius terminal%s\n  %sInstalling from %s%s\n\n' "$gold" "$reset" "$dim" "$site" "$reset"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT INT TERM

fetch "$site/terminal/latest.json" "$work/latest.json"
field() { sed -n "s/.*\"$1\": *\"\([^\"]*\)\".*/\1/p" "$work/latest.json" | head -n 1; }
wheel="$(field wheel)"
expected="$(field sha256)"
version="$(field version)"
python="$(field python)"
python="${python:-3.12}"

case "$wheel" in
  tiberius_terminal-*-py3-none-any.whl) ;;
  *) echo "The site returned an unexpected package name." >&2; exit 1 ;;
esac
if ! printf '%s' "$expected" | grep -Eq '^[0-9a-f]{64}$'; then
  echo "The site returned an unexpected checksum." >&2; exit 1
fi
if printf '%s' "$wheel" | grep -q '/'; then
  echo "The site returned an unexpected package name." >&2; exit 1
fi

echo "  Downloading tiberius terminal $version"
fetch "$site/terminal/$wheel" "$work/$wheel"
actual="$(sha256 "$work/$wheel")"
if [ "$actual" != "$expected" ]; then
  echo "Checksum mismatch: the download was changed or corrupted. Nothing was installed." >&2
  exit 1
fi
printf '  %sChecksum verified%s\n' "$green" "$reset"

if ! command -v uv >/dev/null 2>&1; then
  echo "  Installing uv (an isolated Python manager from Astral)"
  fetch "https://astral.sh/uv/install.sh" "$work/uv-install.sh"
  sh "$work/uv-install.sh" >/dev/null
  PATH="$HOME/.local/bin:$PATH"
  export PATH
fi
command -v uv >/dev/null 2>&1 || { echo "uv didn't install. Open a new terminal and run this installer again." >&2; exit 1; }

echo "  Installing the tiberius command (Python $python, kept separate from any other Python)"
uv tool install --quiet --force --python "$python" "$work/$wheel"
uv tool update-shell >/dev/null 2>&1 || true

printf '\n  %sDone. Run this to start (in a new window if it isn'"'"'t found):%s\n\n      %stiberius%s\n\n' "$green" "$reset" "$gold" "$reset"
printf '  %sSign in with the access code from the latest tiberius email.%s\n\n' "$dim" "$reset"
