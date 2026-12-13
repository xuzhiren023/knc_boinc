#!/usr/bin/env bash
# Start one Codex engineer (or ROLE=review reviewer) session on a ticket in its own worktree.
# Usage: [ROLE=review] [MODEL=.. EFFORT=.. TIER=priority SLOT=0] tools/codex_run.sh S1-01 [extra instruction]
# Lead tool. The Codex sandbox cannot write .git: the engineer leaves changes uncommitted; the lead reviews and commits.
# Network access is on only for tickets whose header says "Network: yes".
set -euo pipefail
ID="$1"; shift || true
EXTRA="${*:-}"
MAIN="$(cd "$(dirname "$0")/.." && pwd)"
TICKET="work/tickets/$ID.md"
[ -f "$MAIN/$TICKET" ] || { echo "no ticket $TICKET" >&2; exit 2; }
WT="$MAIN/.work/$ID"
if [ ! -d "$WT" ]; then
  if git -C "$MAIN" show-ref -q "refs/heads/ticket/$ID"; then git -C "$MAIN" worktree add -q "$WT" "ticket/$ID"
  else git -C "$MAIN" worktree add -q -b "ticket/$ID" "$WT" main; fi
fi
# Engineers have no network by default: give each worktree the lead-fetched pinned sources (scripts/fetch.sh in main).
[ -d "$MAIN/third_party" ] && [ ! -d "$WT/third_party" ] && cp -r "$MAIN/third_party" "$WT/"
ROOT="$(cd "$WT" && pwd -W 2>/dev/null || pwd)"
# Codex CLI: the standalone install (laptop) or the npm package's native exe (workstation); codex.cmd cannot be
# started by python without a shell.
CODEX="$(ls -t "$LOCALAPPDATA"/OpenAI/Codex/bin/*/codex.exe \
  "$APPDATA"/npm/node_modules/@openai/codex/node_modules/@openai/codex-win32-*/vendor/*/bin/codex.exe 2>/dev/null | head -1 || true)"
[ -n "$CODEX" ] || { echo "codex.exe not found" >&2; exit 2; }
NET=false; grep -q 'Network: yes' "$WT/$TICKET" && NET=true
mkdir -p "$MAIN/.codex-logs"
N=$(ls "$MAIN/.codex-logs" | grep -c "^$ID-[0-9]*\.jsonl" || true)
LOG="$MAIN/.codex-logs/$ID-$N.jsonl"; LAST="$MAIN/.codex-logs/$ID-$N-last.md"
PROMPT="You are an engineer on the knc-boinc project. Read AGENTS.md, then implement ticket $TICKET exactly as written.
Use bash. Before compiling, export TMPDIR, TMP and TEMP to \$PWD/build/tmp (create it). Do not run git commands that
write (no commit, branch, add); the lead commits. End by appending the Engineer report to the ticket file. $EXTRA"
# ROLE=review (owner 2026-12-13: reviews go to Codex): read the ticket and its uncommitted/branch diff against main, change
# no code, and write findings to work/reviews/$ID-review-N.md in the worktree; the lead verifies each one.
if [ "${ROLE:-engineer}" = review ]; then
  mkdir -p "$WT/work/reviews"
  PROMPT="You are a code reviewer on the knc-boinc project. Read AGENTS.md and ticket $TICKET (with its Engineer report).
Review the ticket's changes: git diff main...HEAD plus uncommitted changes (git diff, git status). Do not modify any
tracked file and do not run card jobs. You may run the ticket's fast tests. Report only real defects (wrong behaviour,
exactness or packaging risk, a gate that can be bypassed, a test that cannot fail), each with file:line, a concrete
failure scenario and the evidence you ran. Write them, most severe first, to work/reviews/$ID-review-$N.md and end
with a one-line verdict. $EXTRA"
fi
TRUST="projects.\"${ROOT//\//\\}\".trust_level=\"trusted\""
# Windows affinity is set before Codex starts; all children inherit the slot's CPUs (SLOT=0|1|2, 14 logical CPUs
# each; CPUs 42-47 stay free for the lead and the card transfer helpers). TIER=priority is Codex's fast mode.
# WINSANDBOX sets Codex's Windows sandbox backend (default "elevated": the owner set it up on 2026-11-18; commands
# run as the CodexSandboxOffline user, bash, make and the Cygwin compilers work, the toolchain is readable).
# "unelevated" cannot run Cygwin programs. Model default: gpt-6.2-astra (owner 2026-11-18).
MODEL="${MODEL:-gpt-6.2-astra}"; WINSANDBOX="${WINSANDBOX:-elevated}"
python "$MAIN/tools/codex_affinity.py" "$CODEX" exec --json ${MODEL:+-m "$MODEL"} -C "$ROOT" --sandbox workspace-write --dangerously-bypass-hook-trust \
  -c "$TRUST" -c 'approval_policy="never"' -c "model_reasoning_effort=\"${EFFORT:-medium}\"" ${TIER:+-c "service_tier=\"$TIER\""} \
  ${WINSANDBOX:+-c "windows.sandbox=\"$WINSANDBOX\""} \
  -c "sandbox_workspace_write.network_access=$NET" \
  --output-last-message "$LAST" "$PROMPT" < /dev/null > "$LOG" 2>&1
echo "done: $LAST"
