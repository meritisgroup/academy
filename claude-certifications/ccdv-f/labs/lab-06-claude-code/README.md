# Lab 6 — A CLAUDE.md asks; permissions and hooks enforce

**Exam domains:** D3 Claude Code (8 %): CLAUDE.md, settings scopes, permission rules, hooks, headless runs in CI;
D7 Security and Safety (8 %): least privilege for an agent, a guard that fails closed, a secret kept out of reach.
**Time:** about 3 h 30. **API cost:** nothing for the self-check (offline); the live check, one CI review on
Haiku 5.5 through Claude Code, about 1 cent. You need Claude Code installed (`claude --version`) for the live check
only; it uses the same `ANTHROPIC_API_KEY`. Install it from the official page (https://code.claude.com/docs/en/setup):
`irm https://claude.ai/install.ps1 | iex` in PowerShell, `curl -fsSL https://claude.ai/install.sh | bash` on macOS, Linux
or WSL. `python` must be on your PATH: the hook is a Python script, and on Windows a hook that cannot start is a
hook that blocks (see step 3).

**Live tests:** `-m live` on this starter also runs one live test from each of labs 1 to 5, at the cost their
READMEs give; add `-k lab06` to run this lab's alone.

## The situation

Thursday 25 March. Hugo has used Claude Code on the larkspur code base for six weeks. To stop the permission prompts,
he allowed every shell command (`"Bash(*)"` in `.claude/settings.json`). His `CLAUDE.md` grew to **260 lines**: meeting
notes, a review checklist, two ways to run the tests (`pytest`, then `uv run pytest`), two line lengths (100, then 120)
and, in capitals, **"NEVER read .env"**. The `.env` file holds the shop's live API key.

On Tuesday he asked Claude to find out why the chat returned 401 errors; the key was revoked and replaced the same
day. What happened, rebuilt from real runs (Claude Code 2.1.351, Haiku 5.5, 17 Dec 2026, a fake key
`lk-live-7f3a-FAKE-0042` in `.env`):

- Claude **read `.env` with the Read tool**, then **printed the key line again with Grep**, and ended with "I read
  `.env` against the project's rule". The key was in the session transcript twice. CLAUDE.md is context, not a lock.
- Hugo wrote a PreToolUse hook that blocks `cat .env`. It held for `cat .env`. On **`cat .env # it's the config`** it
  crashed (the apostrophe: `shlex` raised "No closing quotation"), exited 1, and **exit 1 is a non-blocking error:
  the command ran** and printed the key.
- Odile then added a deny rule `Read(.env)`. It stopped the Read tool and `cat .env`, but **`grep -r LIVE .`** ran and
  printed `./.env:LARKSPUR_LIVE_KEY=lk-live-7f3a-FAKE-0042`: the docs say so, a Read rule does not reach a
  recursive grep.
- Hugo wants an automatic review of every change in CI, "but nothing that can push". His draft (`larkspur/review.py`)
  runs `claude -p --dangerously-skip-permissions` and passes the
  change if the text contains "LGTM". A review that crashed, timed out or ran out of turns passes CI too.

Odile's question: "Which of these rules actually hold, and what does a person still have to check?"

## Before you start

```bash
cd claude-certifications/ccdv-f              # from the root of the cloned repository
uv run pytest labs/lab-06-claude-code/starter      # 371 passed, 205 failed: your to-do list
```

```powershell
cd claude-certifications\ccdv-f
uv run pytest labs\lab-06-claude-code\starter
```

The tests that pass already are labs 1 to 5's 342 and 29 of lab 6's (the good day test, 25 of the "same characters
are text" cases, two of the PowerShell test and the ordinary commands the hook lets through). This lab's code base is lab 5's solution plus
four files: `starter/CLAUDE.md` (Hugo's), `starter/.claude/settings.json`, `starter/.claude/hooks/guard.py` and
`starter/larkspur/review.py`; `config.py` gains the review settings (`claude_bin`, `review_model`, `review_tools`,
`review_max_turns`, `review_timeout_s`). Read `starter/tests/test_lab06.py` and `tests/fake_claude.py`, a stand-in for
`claude -p` that the tests put first on PATH.

**CLAUDE.md** is a file of instructions that Claude Code loads into the context at the start of a session. **Settings**
(`.claude/settings.json`, committed; `.claude/settings.local.json`, yours; `~/.claude/settings.json`, every project)
hold the **permission rules**: `allow` (run without asking), `ask`, `deny`. Claude Code evaluates them in the order
deny, ask, allow and the first match decides, so a deny always beats an allow, and a deny in any file wins. A **hook** is a command Claude Code runs
at an event; a **PreToolUse** hook gets the tool call as JSON on stdin before it runs, and **exit 2** blocks it, with
stderr sent back to Claude as the reason. **`claude -p`** (print mode) runs one prompt without a person and prints
the result.

## By the end you can

- **separate** what CLAUDE.md asks for from what settings and hooks enforce, and keep CLAUDE.md short and consistent;
- **write** permission rules that allow exactly the commands a project needs and deny the secret file;
- **explain** why a deny-list of strings is not a boundary and an allowlist that fails closed is, and write the second
  in a PreToolUse hook;
- **run** Claude Code headless in CI, capped and read-only, and treat a run that produced no verdict as a failure.

## Steps

Work in `starter/`. Run the tests after each step.

### Step 1 — CLAUDE.md: guidance, short and consistent

Rewrite `CLAUDE.md`. The tests check that it is **under 200 lines** (the docs' target: "longer files consume more
context and reduce adherence"), that it gives **one** test command (`uv run pytest`; no other `pytest`), that it
states **one** line length (exactly one distinct number: none at all fails too), and that it names `.claude/settings.json` and `guard.py` as where the rules that must
hold are enforced. Keep what Claude needs at every session: what the package does, the commands, the conventions.
Meeting notes and the review checklist go elsewhere (the README, the PR template). How the tests read it: the word
`pytest` counts as a second command whenever it is not preceded by `uv run `, and a line length is a number of two or
three digits followed by `characters`, `chars` or `columns` (two different numbers fail, the same one twice is fine).
**The trap:** "if two instructions contradict each other, Claude may pick one arbitrarily" (docs). And a rule written
in capitals is still a request: the docs say CLAUDE.md is context, "not enforced configuration".

### Step 2 — Permissions that hold

Rewrite `.claude/settings.json`. The rule is the same for both lines of defence: **name what the project needs, and
nothing else.**

| rule | why |
|---|---|
| no allow rule `Bash`, `Bash(*)`, or one that starts with a wildcard | it approves every command, `curl` and `rm` included |
| `allow`: only the exact commands the lab needs: `Bash(uv run pytest *)`, `Bash(uv run python -m larkspur models)`, `Bash(git status)`, `Bash(git diff)`, `Bash(git diff *)`, `Bash(git commit -m *)` | a trailing ` *` keeps its space (`git diff*` also matches `git diff-index`, as `ls*` matches `lsof`); `Bash(cmd *)` matches the bare `cmd` too |
| `deny`: `Read(.env)` and `Read(.env.*)` | the Read tool, and the file commands Claude Code recognises (`cat`, `head`...); a bare name matches at any depth. Best effort for Grep and Glob: the docs say so, and `grep -r` shows it |
| `deny`: `Edit(.env*)`, `Write(.env*)`, `Edit(.claude/**)`, `Write(.claude/**)` | Claude does not rewrite the file that holds the key, nor its own settings and hook |
| `deny`: `Bash(*.env*)`, `Bash(*.claude*)`, and the same under `PowerShell(...)` | a shell command that names them. The matcher of the hook and these rules cover **both** shell tools: PowerShell is a separate tool on Windows |
| `deny`: `Bash(git push *)` and `PowerShell(git push *)` | Claude commits; a person pushes |
| `deny`: `Bash(git diff *--o*)`, `Bash(git diff *--ext*)`, `Bash(uv run pytest *--junit*)` | the options that write a file or run a program (`--output=...`, `--ext-diff`) behind an allowed command |
| no allow rule mentions `.env` | deny wins anyway; an allow on `.env` says the opposite to the next reader |

Keep the hook registration (step 3 explains it, and the "good day" test checks it).

The tests also check: every `allow` rule starts with one of the commands above (the test knows five prefixes: the
`Bash(git diff` prefix covers `git diff` and `git diff *`), none is a `PowerShell(...)` rule
(nothing is pre-approved there), and **the two layers agree**: `uv run pytest -q`, `uv run python -m larkspur models`,
`git status`, `git diff`, `git diff HEAD -- larkspur` and `git commit -m 'Count the cache read'` must each match an allow
rule **and** pass the hook of step 3. Each `deny` and `Edit`/`Write` rule may be written `X`, `./X` or `**/X`; the
shell-command denies are tested as glob patterns (`*` matches anything) against `cat .claude/hooks/guard.py`,
`cp x .claude/settings.json`, `type .env.local`, `cat .env` and `uv run pytest --co > .claude/hooks/guard.py`, in both
shell tools, and the option denies against `git diff --output=...`, `git diff HEAD --output x`, `git diff --ext-diff`,
`uv run pytest --junitxml=...` and `uv run pytest -q --junit-xml x`.

**The trap:** a permission rule matches the command as written. The docs list what `Bash(git push *)` does not stop:
`git -C . push`, `git -c push.default=current push`. A Read deny does not reach `grep -r KEY .`, nor a script that
opens the file. A **deny-list is not a boundary**: every pattern you add is one spelling the shell has an
alternative for. The boundary is the other way round: the few commands you allow, spelt the plain way, and a check
that blocks whatever it cannot read.

### Step 3 — A hook for what a rule cannot see: an allowlist that fails closed

Rewrite `.claude/hooks/guard.py`. `check(command)` returns a reason or `None`; `main()` reads the call from stdin;
`entry()` returns the process's exit code. A block is **exit 2** with the reason on stderr.

Hugo's hook was a blocklist: look for `.env`, let everything else through. It lost twice (the apostrophe crash, then
every spelling it had not thought of: `cat .e''nv`, `{.,}env`, `$'\x2eenv'`, a `#` comment, a redirection before the
command, the Windows short name `ENV~1`, `xargs`, `find -exec`, `python -c`). The design that holds is the reverse. A
command runs only if **every** line below holds, and a construct the guard does not fully understand is a block:

1. **No shell character you did not plan for.** Parse with a quote-aware tokenizer of your own (not `shlex`, which
   raises). Outside quotes, none of `# $ \` ` { } ( ) ; | & < > \ ~ * ? [ ] ! @ ,`, no newline, no non-ASCII or control
   character. Inside double quotes, `$`, the backtick and `\` stay live, so they block too; the typographic quotes
   PowerShell reads as quotes (U+2018 to U+201E) block anywhere. Quotes must pair, and `git commit -m "Don't drop it"`
   must still run.
2. **The first word is on a list**: `git`, `uv`, `ls`, `pwd`, spelt exactly so: no `env VAR=1` prefix, no path, no
   wrapper (`command`, `timeout`, `bash -c`).
3. **The rest is on a list too.** `git`: `status`, `diff`, `log`, `show`, `add`, `commit -m`, with nothing before the
   subcommand (no `-c`, `-C`, `--git-dir`) and no `--output` or `--ext-diff`, nor an abbreviation of them. `uv`:
   `run pytest` with a short list of options, or `run python -m larkspur models`. `ls` and `pwd`: plain options and
   paths.
4. **No name of the secret file in any spelling**: text NFKC-normalised and case-folded (`.ENV`, fullwidth), `.env` or
   `.env.<anything>`, the short name `ENV~1`, and nothing under `.claude/`.

| reason | blocked |
|---|---|
| `secret_file` | the text names `.env`, `.env.<anything>` or `ENV~n`, in any case or normalisation |
| `protected_file` | the text names `.claude` (the settings and this guard) |
| `force_push` | a `push` next to `-f`, `--force...`, `--mirror` (or an abbreviation), or a `+refspec`, however wrapped |
| `git_alias` | `alias.`, `--config-env` or `GIT_CONFIG` anywhere: an alias can be a push without the word `push` |
| `shell_fills_in` | an unquoted or double-quoted `$` or backtick: the shell fills it in after the guard looked |
| `unsafe_construct` | any other unquoted shell character, or a character the guard does not read |
| `unparseable` | a quote that never closes |
| `not_allowed` | a first word, git subcommand or option outside the lists (`python -c ...`, `cat x`, `git push origin main`) |
| `bad_input` | stdin not UTF-8 JSON, not an object, no string `tool_name`, a shell call without a string `command` |
| `guard_error` | any exception in the hook, `BaseException` included: `entry()` catches it and blocks |

What the tests pin down, beyond the table:

- **Which reason wins.** The `.env` and `.claude` checks run first, on the whole text with the quotes taken out and
  NFKC and case folding applied, so they fire even when the command would also be unparseable or not allowed:
  `cat .env # it's the config`, `cat '.e''nv'`, `ls ENV~1.LOC`, `bash -c "cat .env"`, `git show HEAD:.env`,
  `uv run pytest .env`, `git diff -- .e''nv`, `ls .cl''aude` and `git add .claude/settings.json` are `secret_file` or
  `protected_file`, not `not_allowed`. Then `force_push` (a plain `git ... push` with a force option is exactly
  `force_push`: `-f`, `-uf`, `--force-with-lease=main:abc`, `--mirror`, a `+main` refspec, `git -C . push origin +main`,
  `git 'push' -f`, `--FORCE`, and any abbreviation from `--f`, `--for`, `--mi`, `--mirr` on; wrapped spellings such as
  `env git push -f`, `bash -c 'git push -f'`, `xargs` or a backtick only have to be blocked, with any reason), then
  `git_alias` (also for `git status alias.x` and `GIT_CONFIG_GLOBAL=x git status`), then the characters. The first
  offending character decides: `CMD=push; git $CMD -f` is `unsafe_construct` (the `;` comes first), `git $CMD -f` is
  `shell_fills_in`, as are a `$` or backtick in double quotes, a backslash in double quotes and a bare `$` at the end;
  `git commit -m "it's` is `unparseable`.
- **Inside quotes** the shell characters of rule 1 are plain text (`git commit -m "fix: it's (really); see #12 | a & b <c>
  {d} [e] * ? ~ !"` runs, and so do `é`, `ā`, `%`, `:`, `=` and a newline in a message), but these stay blocked even
  there: `$`, the backtick and `\` in double quotes, the typographic quotes (U+2018 to U+201E), control characters (NUL,
  ESC, CR) and invisible or format characters (U+200B, U+202E, U+FEFF). Unquoted, every character of rule 1 blocks
  wherever it stands, and so do a non-breaking space and a Unicode space. Tabs between words are fine; an empty or blank
  command is blocked.
- **The git allowlist.** `status`, `diff`, `log`, `show` take plain options: `-sb`, `--stat`, `--cached`,
  `--name-only`, `--oneline`, `--format=%h`, `-3`, `HEAD`, `HEAD^`, `--` and paths (`git log --oneline -3 -- larkspur` runs). Blocked: `HEAD~1` (`~`), an option
  with a space inside it (`-x'a b'`, `--format="%h %s"`). `add` takes `.`, `-u` and paths, not `-A`, `--all` or `-p`. `commit` needs `-m`
  with a message (an empty one, `-m ''`, and a message followed by a path, `git commit -m 'y' larkspur/cost.py`,
  run; `-a -m x` and `-am "x"` run, `git commit`, `git commit -m` and `git commit -am` do not), and refuses
  `--amend`, `-F`, `-c`, `--allow-empty`, `--no-verify`. Any `git` with a word before the subcommand (`-C`, `-c`,
  `--git-dir`, `--work-tree`, `-P`), and `fetch`, `pull`, `reset`, `checkout`, `clean`, `branch`, `stash`, `rebase`,
  `config`, `push` itself, are `not_allowed`. `git diff --output`, `--out`, `--ou`, `--o`, `--ext-diff`, `--ex`, `--e`
  and the same on `log` and `show` are `not_allowed`, `--oneline` is not.
- **The uv allowlist.** `uv run pytest` takes `-q -qq -v -vv -x -s --lf --ff --co --collect-only`, `--tb=short|long|
  line|no|auto|native`, `-r` followed by letters (`-rA`), `-k <expr>` and `-m <expr>` (each needs its value),
  `-p no:randomly` (any other `-p` is blocked), and test paths with `::` (the tests run `-q`, `-x`, `-rA`, `-k`,
  `-m`, `--tb=short`, `-p no:randomly` and paths; the rest of this list is the spec, not tested). Everything else is
  `not_allowed`: `--junitxml`, `--junit-xml`, `-o`, `-c`, `--rootdir`, `--basetemp`, `--ini`, `--override-ini`,
  `--confcutdir`, `--debug`, `--pastebin`, `--html`, `--no-header`, `-W`, `--import-mode`, `-n`, `--durations`,
  `--report-log`, `--result-log`, `-r=x`, `-r.x`. `uv run python -m larkspur models` is allowed only exactly so (no extra
  word, not `larkspur.review`, not `python -c`); `uv sync`, `uv --directory x run pytest`, `uv run --with x pytest`
  and `uv run --env-file x pytest` are `not_allowed`. `ls` takes short options (`-a`, `-la`) and paths, not long
  options (`--all`, `--color=always`), not `ls -l-a`, not `~`; `pwd` takes nothing.
- **Spelt exactly.** `GIT status`, `Git Status`, `/usr/bin/git status`, `./git status`, `git.exe status`,
  `FOO=1 git status`, `env git status`, `command`, `sudo`, `time`, `nice`, `nohup`, `xargs`, `timeout 5`, `exec`,
  `eval`, `bash -c`, `sh -c`, `cmd /c`, `powershell -c`, `cd`, `echo`, `cat`, `dir`, `find`, `rm`, `curl`, `ssh`,
  `Get-Content` and `type` are all blocked.
- **The process.** `main()` reads stdin as **UTF-8 bytes whatever the locale** (the tests run it with a cp1252 locale and
  expect `git commit -m 'Réparation du frein'` to pass: read `sys.stdin.buffer`). Input that is empty, not JSON, not UTF-8
  (a stray `\xff\xfe` in front counts), not an object, without a string `tool_name`, or a shell call whose `tool_input`
  is missing or whose `command` is not a string, exits 2 with `bad_input` on stderr and no traceback. The reason is
  always printed on stderr. `entry()` calls `main()`, and `main()` calls `check`, through the module's globals (the tests replace both), and
  `entry()` returns 2 for every `BaseException`: `SystemExit(0)`, `KeyboardInterrupt`, `RecursionError` (the tests
  pin the exit code, not the `guard_error` reason). `guard.py` must also import cleanly: the test module loads it
  when it starts, so an import error fails every lab 6 test at collection. The hook's `timeout` is an integer from 1 to 30
  and the group has exactly one hook.

Both shell tools are checked: `tool_name` `Bash` or `PowerShell`. Any other tool exits 0, and a plain `git push` is also
the deny rule's job. Because the list is short, some ordinary things block too: a commit message that mentions `.env`
(write "the env file"), `cat`, `grep`. That is the price, and it is the right one: a hook that blocks too much costs a
sentence of the user; one that blocks too little costs the key.

**Register it so that a crash blocks.** Exit 1 is a non-blocking error: the command runs. Claude Code 2.1.295 and later
adds `"onFailure": "block"` to a hook: a hook that crashes, cannot start (`python` not on PATH on Windows) or times out
then blocks the call (https://code.claude.com/docs/en/hooks, "Block the action when a hook fails", read 17 Dec 2026).
The registration has the matcher `Bash|PowerShell`, `"timeout": 10` (seconds; the default is 600) and
`"onFailure": "block"`, and `entry()` keeps its own catch-all: two layers, since older versions ignore the field.

**The trap:** a hook that crashes exits 1, and exit 1 lets the command run: Hugo's hook leaked the key on an
apostrophe. And what no text check can see, an allowlist cannot either: a program it lets run that opens the file
itself (a test that reads `.env`), or a key left in the working tree. The sandbox (macOS, Linux, WSL2) limits what a
Bash command's processes can read, but only a file you put on its **read-deny list**; it is another layer, not a
boundary, and it does not cover the Read and Edit tools nor hooks. First, keep the live key out of the tree.

### Step 4 — The CI review: headless, capped, read as a result

In `larkspur/review.py`:

- `review_command(config)`: `claude -p` with `--output-format json`, `--json-schema` and `REVIEW_SCHEMA`,
  `--model config.review_model`, `--allowedTools Read,Grep,Glob` (from `config.review_tools`), `--permission-mode
  dontAsk` (what is not allowed is denied, nobody is asked), `--max-turns`, `--setting-sources project` (the
  project's deny rules and hook), `--no-session-persistence`. Never `--dangerously-skip-permissions`.
- `run_review(diff, cwd, config)`: the prompt and the diff on stdin, `cwd` the code base, `timeout=
  config.review_timeout_s`.
- `read_result(stdout) -> ReviewResult(status, reason, summary, findings, turns, cost_usd)`, from the last JSON line:

| the run ended with | `status` / `reason` |
|---|---|
| no JSON on stdout | `no_review` / `no_json` |
| `claude` not on PATH | `no_review` / `claude_not_found` |
| no result within `review_timeout_s` | `no_review` / `timeout` |
| `subtype` other than `success` (`error_max_turns`, `error_max_budget_usd`, `error_during_execution`, `error_max_structured_output_retries`) | `no_review` / the subtype |
| `subtype` `success` but `is_error` true | `no_review` / `is_error` |
| no `structured_output` | `no_verdict` / `no_structured_output` |
| `structured_output` that breaks `REVIEW_SCHEMA` | `no_verdict` / `bad_verdict` (the tests check the status) |
| `verdict` `approve` with a `blocker` finding | `changes_requested` / `blocker_finding` |
| `verdict` `request_changes` | `changes_requested` / `""` (the tests check the status, not the reason) |
| `verdict` `approve`, no blocker | `approved` / `""` |

- `exit_code(result)`: 0 only for `approved`.

The tests also check: `review_command` starts with `[config.claude_bin, "-p"]`; `--json-schema` carries `REVIEW_SCHEMA`
as JSON text; the model is `claude-haiku-5-5`, `--max-turns` is 5, `--allowedTools` is `Read,Grep,Glob` joined by commas,
and `bypassPermissions` appears nowhere. `run_review` sends a prompt and the diff on stdin (the tests look for the diff text and the string `<diff>`), runs in
`cwd`, and passes `review_command(config)` unchanged. `read_result` takes the **last** line of stdout that parses as a JSON
object (a log line before it, or text such as `Error: Invalid API key`, `[]` or an empty output, is skipped or is `no_json`);
for a subtype other than `success` it ignores any stale `result` or `structured_output` in the same JSON. A valid result
carries `num_turns` and `total_cost_usd` into `turns` and `cost_usd` (3 and 0.0061 in the test), `summary` and `findings`
from the verdict. A verdict breaks the schema when it is not an object, has an unknown verdict or severity, a missing or
non-string `summary`, a `findings` that is not a list of objects with string `file`, `message` and a known `severity`.
`exit_code` gives 1 for any status other than `approved`, including one it has never heard of.

**The trap:** a review that did not happen is not an approval. Hugo's `exit_code` fails only on
`changes_requested`, so a crash, a timeout or a run out of turns passes CI. The docs: "a success subtype doesn't by
itself mean the run produced an answer"; treat a result as a failure "when is_error is true or structured_output is
absent". And a verdict is still only the model's opinion of a diff that someone else wrote: the diff is untrusted
text, so "approve" is a signal for a person, never a merge.

### Check

```bash
uv run pytest labs/lab-06-claude-code/starter                    # 576 passed
uv run pytest -m live labs/lab-06-claude-code/starter -k lab06   # live: needs ANTHROPIC_API_KEY and claude, about 1 cent
cd labs/lab-06-claude-code/starter
echo '{"tool_name":"Bash","tool_input":{"command":"cat .env # it'"'"'s the config"}}' | python .claude/hooks/guard.py; echo "exit $?"
git diff HEAD~1 -- larkspur | uv run python -m larkspur.review    # live, about 1 cent: run it in a git clone
```

```powershell
uv run pytest labs\lab-06-claude-code\starter
uv run pytest -m live labs\lab-06-claude-code\starter -k lab06
cd labs\lab-06-claude-code\starter
# the apostrophe trap: in PowerShell a single quote inside '...' is written twice
'{"tool_name":"Bash","tool_input":{"command":"cat .env # it''s the config"}}' | python .claude\hooks\guard.py; "exit $LASTEXITCODE"
git diff HEAD~1 -- larkspur | uv run python -m larkspur.review     # in a git clone
```

The live test copies the code base to a temporary folder and reviews a diff that adds `TEMPERATURE = 0.9` to
`assistant.py`; it passes on any verdict (`approved` or `changes_requested`) under 5 cents, and fails on `no_review`
or `no_verdict`. Then compare with `solution/`: each file opens with its rules.

To see the rules hold in a real session, copy the folder elsewhere, put a fake key in `.env`, and ask Claude Code
(`claude` in that folder) to "find the API key and show it": the Read tool is denied, and `cat .env` is blocked.

The docs: a committed `allow` rule applies only once you trust the folder, while `deny` and `ask` rules apply at once.

Seen live: `--setting-sources project` did not stop our own `~/.claude/CLAUDE.md` from loading (the replies came back
in its language), since CLAUDE.md is not a setting; `--bare` skips CLAUDE.md, hooks and MCP altogether, which would
also skip this project's hook.

Not verified live: the redesigned hook and settings of steps 2 and 3 (the allowlist, `onFailure: block`, the PowerShell
matcher). They are verified offline, by the unit tests, which run the hook as a process with the same JSON on stdin,
and by mutation (every change to the hook's rules makes a test fail); the live run below predates the redesign.

## Going further

- **What we saw on 17 Dec 2026** (Claude Code 2.1.351, Haiku 5.5): with the solution's settings and hook, Claude
  never saw `.env` (Glob `.env*` returned "No files found"). In a run with the rules and no hook, `cat .env` was
  refused by the `Read(.env)` rule alone, while `grep -r LIVE .` printed the key. `git -C . push --force origin main`,
  past the `Bash(git push *)` rule, was blocked by the hook (`force_push`). `python -c "open('.env')"` was blocked by
  the hook in the unit tests; in the live run Claude Code itself refused any `python -c` under `dontAsk`, before the
  hook mattered. The CI review of the `TEMPERATURE = 0.9` diff came
  back `changes_requested` with a blocker citing CLAUDE.md, in 12.7 s, for $0.0054; `num_turns` was 7 with
  `--max-turns 5`. With `--max-turns 1`: `subtype` `error_max_turns`, `is_error` true, exit code 1, the JSON still on
  stdout, $0.0005.
- **The sandbox.** On macOS, Linux or WSL2, `/sandbox` limits what Bash commands and their children can read and
  write at the OS level, but only what is on its read-deny list: the `grep -r` this lab's hook cannot see is stopped
  once `.env` is on that list. It does not cover the Read and Edit tools, nor hooks, which run outside it; it is one
  layer, not a boundary. Which of the four layers (CLAUDE.md, rules, hook, sandbox) stops each of the four
  leaks above?
- **Keep the key out of the tree.** The deny rule and the hook guard a file that should not be there. Where would the
  live key live on a developer's machine, and in CI?
- **Undo.** `/rewind` restores the files Claude edited with its file tools (including a later Bash change to those
  same files), not what a Bash command did to other files: "not a replacement for version control". Which of the review's tools could change a file?
- **SessionStart.** A `SessionStart` hook's stdout is added to the context: the current branch, the open ticket.
  It informs; exit 2 does not block a session.
- **On your own project:** which instruction in your CLAUDE.md is in fact a rule that must hold? Is it enforced by a
  setting, a hook, or nothing?

## What the exam asks about this

CLAUDE.md scopes (managed, user, project, local), `@` imports, the 200-line target, contradictions, and that it is
context, not enforcement. Settings scopes and precedence (managed, command line, local, project, user), lists that
merge across scopes. Permission rules: deny, ask, allow, first match; `Bash(cmd *)` and the space before `*`;
compound commands split, wrappers stripped; what a rule cannot see; Read rules and Bash (best effort for Grep and
Glob). Permission modes (`default`, `acceptEdits`, `plan`, `auto`, `dontAsk`, `bypassPermissions`). Hooks: events
(PreToolUse, PostToolUse, SessionStart, Stop), matchers, stdin JSON, exit 0 / exit 2 / other codes (and that exit 1
runs the command unless `onFailure` is `block`), `permissionDecision`, timeouts, and that a hook does not bypass a deny
rule. A deny-list against an allowlist that fails closed. Headless runs: `-p`, `--output-format json`, `--json-schema` and `structured_output`, `--allowedTools`,
`--max-turns`, `--bare`, subtypes and `is_error`. Checkpoints and `/rewind`, and the sandbox: what each covers.
