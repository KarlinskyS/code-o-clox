# AGENTS.md

## Language

Respond to the user in this repo only in Russian, regardless of what
language they write in or what language this file is written in.

## Before Implementing

Work like a contractor who pays for rework. Catch wrong assumptions early.

### Investigate before asking

Read the relevant code first. If the answer is discoverable in under a minute,
investigate it yourself.

### Produce this, then stop (for non-trivial work)

**Goal** — restate the task, including acceptance criteria.

**Blocking questions (0-3)** — only when a wrong answer would force throwing
work away. Include a recommended default. If nothing blocks: "none."

**Assumptions** — max five, load-bearing.

**Plan** — files, order, rejected alternatives.

Then stop. Do not implement until approved.

## File map

| File | Responsibility |
|---|---|
| `codeoclox.py` | App entry + `AppDelegate`: status item, popover, overlay dismiss, timers, notifications |
| `card_view.py` | Popover NSView tree (`build_card`) |
| `codex_api.py` | OAuth from `~/.codex/auth.json`, wham/usage fetch |
| `formatting.py` | Locale-aware reset / updated-at strings |
| `i18n.py` | Language detection + string tables via `t()` |

## Data source

`GET https://chatgpt.com/backend-api/wham/usage` with:
- `Authorization: Bearer <tokens.access_token>`
- `ChatGPT-Account-Id: <tokens.account_id>`

from `~/.codex/auth.json` (written by `codex login`). Returns
`rate_limit.primary_window.used_percent` + `reset_at` (unix epoch).
Undocumented; can change.

Poll every 5 minutes. Do not fetch on every popover open.

## Popover dismiss / icon notes

Same dual-mechanism dismiss (overlay + global monitor) and WindowServer
caveats as Caude o'clock — see that project's AGENTS.md if touching those paths.

## PyObjC selector rule

For methods with args on `NSObject` subclasses: trailing-underscore Cocoa
style (`name_`). Leading-underscore private helpers must not introduce
unexpected argument counts (see Caude o'clock AGENTS.md).
