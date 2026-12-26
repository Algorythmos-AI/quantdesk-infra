#!/usr/bin/env bash
# The bot's own files, taken over and given back. Every release of the bot that ever was on main runs its own tests; what
# they write is read by the version that ships, and what that one writes is read by the version that runs today.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd); W=$PWD/botwork; L=$PWD/looks-bot; mkdir -p "$W" "$L"
git clone -q https://github.com/Algorythmos-AI/quantdesk-options-clone.git "$W/repo"
OLD=${CLONE_OLD:0:7}; NEW=${CLONE_NEW:0:7}; ALL="c4f2d8d d1176b0 c5e90b4 9dd5ab9 a193b20 dfdecf1 1ca288a 7672b80 $NEW"
for v in $ALL; do
  git -C "$W/repo" worktree add -q --detach "$W/$v" "$v"; uv venv -q --python 3.12 "$W/v-$v"
  (cd "$W/$v" && export VIRTUAL_ENV="$W/v-$v" && uv pip install -q --require-hashes -r requirements-dev.txt && uv pip install -q --no-deps -r requirements-core.txt \
    && if [[ -f requirements-dev-extra.txt ]]; then uv pip install -q --no-deps -r requirements-dev-extra.txt; fi) || echo "HARNESS: $v not installed"
  mkdir -p "$W/c-$v"
  (cd "$W/$v" && CORPUS="$W/c-$v" PYTHONPATH="$here:src:." "$W/v-$v/bin/python" -B -m pytest -q -p bot_corpus --basetemp="$W/t-$v" 2>&1 | tail -3 | sed "s/^/$v its own tests: /")
done
py() { local v="$1"; shift; (cd "$W/$v" && PYTHONPATH="src:." "$W/v-$v/bin/python" -B "$@"); }
{
for v in $ALL; do [[ $v == "$NEW" ]] && continue
  echo "== written by $v, read by $NEW"; py "$NEW" "$here/bot_read.py" "$W/c-$v" "$W/t-$v" "$W/n-$v"
  echo "== the same, read by $v itself"; py "$v" "$here/bot_read.py" "$W/c-$v" "$W/t-$v" "$W/o-$v"
  if cmp -s "$W/n-$v/said.json" "$W/o-$v/said.json"; then echo "journals and latches: both say the same"; else echo "journals and latches: DIFFERENT"; diff "$W/o-$v/said.json" "$W/n-$v/said.json" | head -20; fi
  echo "== the morning start of $NEW over them"; py "$NEW" "$here/bot_arm.py" "$W/c-$v"
done
echo "== THE WAY BACK: written by $NEW, read by $OLD"; py "$OLD" "$here/bot_read.py" "$W/c-$NEW" "$W/t-$NEW" "$W/b-$NEW"
echo "== taken over by $NEW and saved, then read by $OLD again"; mkdir -p "$W/none"; py "$OLD" "$here/bot_read.py" "$W/n-$OLD" "$W/none" "$W/b-$OLD"
} 2>&1 | tee "$L/bot.txt"
