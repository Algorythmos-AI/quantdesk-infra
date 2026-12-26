#!/usr/bin/env bash
# The bot's own files, taken over and given back. Every release of the bot that ever was on main runs its own tests; what
# they write is read by the version that ships, and what that one writes is read by the version that runs today.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd); W=$PWD/botwork; L=$PWD/looks-bot; mkdir -p "$W" "$L"
git clone -q https://github.com/Algorythmos-AI/quantdesk-options-clone.git "$W/repo"
OLD=${CLONE_OLD:0:7}; NEW=${CLONE_NEW:0:7}; ALL="c4f2d8d d1176b0 c5e90b4 $NEW"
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
  py "$v" "$here/bot_said.py" "$W/t-$v" > "$W/said-old-$v" 2>&1; py "$NEW" "$here/bot_said.py" "$W/t-$v" > "$W/said-new-$v" 2>&1
  echo "== journals written by $v: $(wc -l < "$W/said-old-$v") read by both, raised: $(grep -c raised "$W/said-new-$v")"; cmp "$W/said-old-$v" "$W/said-new-$v" && echo "both say the same"
  echo "== the morning start of $NEW on them"; py "$NEW" "$here/bot_journals.py" "$W/t-$v"
done
echo "== a whole morning of $NEW over one old plan"; py "$NEW" "$here/bot_monday.py"
} 2>&1 | tee "$L/bot.txt"
