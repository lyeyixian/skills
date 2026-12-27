#!/usr/bin/env bash
# Make sure that the count of diff-upstream.sh includes list items, blank lines
# and files that only one side has. The test needs no network.
# Usage: scripts/diff-upstream.test.sh
set -euo pipefail
scripts="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

up="$tmp/github/mattpocock/skills.git"
fork="$tmp/fork/skills/tdd"
mkdir -p "$up/tdd" "$tmp/fork/scripts" "$tmp/fork/skills"
cp "$scripts/diff-upstream.sh" "$tmp/fork/scripts/"
cat >"$up/tdd/SKILL.md" <<'MD'
# Test-Driven Development

- **Red before green.** Write the failing test first.
- **Refactoring is not part of the loop.** It belongs to the `code-review` skill.
MD

# Git reads the settings below in place of the user's own, and gets the
# upstream from $tmp when the script asks for github.com.
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL="$tmp/gitconfig"
git config --global user.name test
git config --global user.email test@example.com
git config --global uploadpack.allowFilter true
git config --global uploadpack.allowAnySHA1InWant true
git config --global "url.file://$tmp/github/.insteadOf" https://github.com/
git init -q "$up"
git -C "$up" add .
git -C "$up" commit -qm upstream
echo "tdd mattpocock/skills $(git -C "$up" rev-parse HEAD) tdd" >"$tmp/fork/UPSTREAM"

failed=0
# expect <case> <output line>: compare the script's output, then undo the edits.
expect() {
  local got
  got="$("$tmp/fork/scripts/diff-upstream.sh")" || true
  if [[ "$got" == "$2" ]]; then
    echo "ok    $1"
  else
    printf 'FAIL  %s\n  want: %s\n  got:  %s\n' "$1" "$2" "$got"
    failed=1
  fi
  reset
}
reset() {
  rm -rf "$fork"
  cp -R "$up/tdd" "$fork"
}
reset

echo '- **One slice at a time.** One test per cycle.' >>"$fork/SKILL.md"
expect "counts an added list item" "changed  tdd (1 lines)"

printf '\nRun the tests after each change.\n' >>"$fork/SKILL.md"
expect "counts an added blank line" "changed  tdd (2 lines)"

rm "$fork/SKILL.md"
expect "counts the lines of a removed file" "changed  tdd (4 lines)"

exit $failed
