#!/bin/sh
# Installs the skill for every project of this user. Run: sh install.sh
set -e
here=$(cd "$(dirname "$0")" && pwd)
target="$HOME/.claude/skills/reportgen-skill"
python=""
for candidate in python3 python; do   # on Windows, python3 can be a store shortcut that runs nothing
  if [ "$("$candidate" -c 'import sys; print(sys.version_info >= (3, 10))' 2>/dev/null | tr -d '\r')" = "True" ]; then python=$candidate; break; fi
done
[ -n "$python" ] || { echo "Python 3.10 or newer is required." >&2; exit 1; }
if [ "$here" != "$target" ]; then
  mkdir -p "$target"
  for item in SKILL.md LICENSE NOTICE.md requirements.txt assets examples references scripts tests themes commands install.ps1 install.sh; do
    cp -R "$here/$item" "$target/"
  done
fi
# Short commands: /report, /rapor and /reportgen open the same skill as /reportgen-skill.
mkdir -p "$HOME/.claude/commands"
for file in "$here"/commands/*.md; do
  place="$HOME/.claude/commands/$(basename "$file")"
  if [ -e "$place" ] && ! grep -q reportgen-skill "$place"; then echo "Kept your own command: $place" >&2; continue; fi
  cp "$file" "$place"
done
"$python" -m pip install --quiet --disable-pip-version-check -r "$target/requirements.txt"
"$python" "$target/scripts/report.py" doctor
echo "Installed: $target"
