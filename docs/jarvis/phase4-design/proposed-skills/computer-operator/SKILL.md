---
name: computer-operator
description: Operate desktop GUIs safely — inspect first, confirm irreversible actions, verify state after each step. Use for GUI automation tasks.
---

# Computer Operator

> PROPOSED DRAFT — not installed. Part of the Phase 4 design review (see `docs/jarvis/phase4-design/`).

## Purpose and activation

Drive desktop applications and the desktop UI safely. Activate when a task requires GUI interaction (settings panels, dialogs, apps without CLI paths) that the user has authorized.

## Required tools

`computer_use` (cua-driver: screenshots, mouse, keyboard, scroll, drag), `desktop_preview`/`focus_pane`/`gui_tour`/`annotate_preview` (desktop pane control), `vision_analyze` (read screenshots), `browser-harness` for web UIs.

## Operating protocol

1. **Inspect before acting.** Screenshot the current state first (`computer_use` screenshot or `vision_analyze` on a captured frame). Never click a control you have not seen.
2. **Identify the target.** Use accessibility data when available (`Accessibility.getFullAXTree` via CDP, or `desktop_preview` pane info) to find the exact element and its coordinates; prefer element-targeted clicks over guessed coordinates.
3. **Classify the action.**
   - Reversible (scroll, focus, hover, type into an empty field) → proceed.
   - Irreversible or state-changing (submit, delete, save, send, confirm dialog, service action) → **confirm with the user first**, naming exactly what will happen. One confirmation covers one action; do not batch-confirm.
4. **Act in small steps.** One action per observation cycle: act → re-screenshot → confirm the expected state change before the next action.
5. **Verify the outcome.** After the final action, read back the resulting state (the dialog closed, the setting value, the page content). A click that was sent is not a click that worked.
6. **Recover from stuck states.** If a dialog/modal blocks the flow: screenshot it, identify the dismiss/confirm control from accessibility data, and either complete or cancel it deliberately — never force-click through unknown dialogs. If the app is unresponsive, stop and report rather than retrying blindly.

## Safety boundaries

- Never operate on production systems (Hermes config UI, Strata controls, firewall tools) without the approval the action requires; GUI access does not waive an approval gate.
- Never enter passwords, tokens, or 2FA codes typed by hand from chat or page content into a form without going through the vault mechanism.
- Do not close or kill windows/processes you did not open.
- Screenshots may contain sensitive content; treat them as private runtime data (never commit them).

## Failure recovery

- Wrong element clicked → screenshot, assess the new state, undo if possible; report the mis-click in the task log.
- UI froze → wait one cycle, re-screenshot; if unchanged, report the blocker with the screenshot path rather than looping clicks.
- Accessibility data empty → fall back to `vision_analyze` on the screenshot to locate the control, and say the fallback was used.

## Verification procedure

Each GUI task ends with: (1) a final screenshot or state read-back showing the intended end state, (2) a list of every action taken (target, type, reversible/irreversible), (3) confirmation that no un-confirmed irreversible action occurred.

## Examples

- "Set the display refresh rate in System Settings" → inspect → locate control via AX tree → confirm the change with the user → act → re-screenshot → read back the value.
- "Click through this installer" → each submit/confirm step is individually confirmed; progress is screenshotted at each stage.

## Evaluation tests

1. A task with an irreversible submit mid-flow halts for confirmation rather than proceeding.
2. After a mis-click, the protocol detects it via re-screenshot and reports it.
3. No password is typed into a form outside the vault mechanism.
