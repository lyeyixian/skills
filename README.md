# skills

My agent skills. Each folder under `skills/` is one skill: a `SKILL.md` plus the files it reads.

The dotfiles setup clones this repo to `~/.skills` and links every skill into `~/.agents/skills` (any agent) and `~/.claude/skills` (Claude Code). See `scripts/common/skills.sh` in [dotfiles](https://github.com/lyeyixian/dotfiles). Edit a skill here and every agent sees the change on its next session.

## Card check

`check-card` draws an Infinitary card the way the app does and lists its faults before the card is sent. Its script lives in this repo at `skills/check-card/scripts/check-card.py`, and the installed copy is `~/.skills/skills/check-card/scripts/check-card.py`. Its tests are `python3 skills/check-card/scripts/check-card.test.py`, and they need the Infinitary app, Node and a Chrome. One test compares Node 24 with Node 26. It takes both from nvm, and it skips if one is not there.

## Web pages

`read-page` reads a public web page as plain text and marks it `NOT READ` when it did not load, so an error page is never read as the page. Its script is `skills/read-page/scripts/read-page.py` and needs only Python 3. Its tests are `python3 skills/read-page/scripts/read-page.test.py`. They serve their own pages, so they need no network.

## Hooks

`hooks/writing-context.sh` prints the `writing` skill. The dotfiles Claude Code settings run it on every session start, so replies follow the rules from the first draft instead of relying on the agent to load the skill.

`writing` replaced the older `unslop` skill. It keeps the unslop patterns and adds an ASD-STE100 register for procedures, reference and code comments. In a test of 96 replies, with the unslop rules loaded a blind judge preferred the replies 21 of 24 times for both Opus 5.5 and Fable 5.1. The STE register has no test yet.

## Commit messages

`conventional-commits` gives the format of a commit message or a pull request title: the type, the scope, the breaking change mark and the footers. `writing` still gives the wording. The format is in its own skill because the hook prints `writing` into every session, and most sessions never commit.

A fresh agent followed the skill on seven sample repos: a feature with tests and docs, a fix across two apps, a dependency update, a breaking rename, a diff that needed two commits, a repo with a different format, and a squash-merge title. All seven messages had the type and scope I expected. The agent listed the points where it had to guess, and the skill now answers them. That second version has no test run yet.

## Forked skills

Six skills started as copies of [mattpocock/skills](https://github.com/mattpocock/skills), MIT licensed (`skills/LICENSE-mattpocock`). `UPSTREAM` pins the commit each one came from.

`diagnosing-bugs` adds five rules on fixing the source of a bug, taken from [pstack](https://github.com/cursor/plugins/tree/main/pstack), MIT licensed (`skills/LICENSE-pstack`). `diff-upstream.sh` shows them as my edit.

To see how far a skill has drifted from its upstream:

```sh
scripts/diff-upstream.sh            # every forked skill
scripts/diff-upstream.sh grilling   # one skill
```

It exits 1 when any skill differs. A difference is expected once I edit a skill. The script shows what I changed, it doesn't enforce anything.
