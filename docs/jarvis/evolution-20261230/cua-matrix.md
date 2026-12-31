# CUA Capability Matrix — Bazzite 45 / KWin 6.8.4 / Wayland

Tested: 2026-12-30. Host: Bazzite 45 (Fedora KDE), KWin 6.8.4, Wayland session (`WAYLAND_DISPLAY=wayland-1`), user `nacho`.
Driver: **cua-driver 0.88.0** (`x86_64-linux`, sha256 `07d2de6a…8812`, installed at `~/.cua-driver/packages/releases/0.88.0-x86_64-unknown-linux-gnu/`).

All tests were read-only or light-touch. The daemon was started manually (`cua-driver serve`), exercised, and stopped again (`cua-driver stop`). No Hermes config touched, nothing restarted, no synthetic input delivered.

## Matrix

| # | Capability | Status | Evidence command | Notes |
|---|------------|--------|------------------|-------|
| 1 | Version / help surface | **PASS** | `cua-driver --version`; `cua-driver --help` | 0.88.0. Subcommands: `mcp`, `serve`, `stop`, `status`, `sessions`, `list-tools`, `describe`, `call`, `grant`, `revoke`, `permissions` (macOS only), `recording`, `config`, `telemetry`, `doctor`, `autostart`, `kwin-capture`, `perception`, `dump-docs`, `version`. Tool names work as commands (`cua-driver list_windows` = `cua-driver call list_windows`). |
| 2 | Window discovery | **PASS** | `cua-driver serve` (bg) → `cua-driver list_windows` | 5 top-level windows with pid, title, bounds, z_index, window_id: Brave ×3, Bazzite Portal (yafti), Hermes. Requires the daemon; `call` does not auto-start it. `cua-driver doctor` also reports "Wayland windows: connected, 5 top-level windows" without the daemon. |
| 3 | kwin-capture status | **PASS (already on)** | `cua-driver kwin-capture`; `cua-driver kwin-capture status` | Was already **on** (flag file `~/.cua-driver/kwin-window-capture` = `on`, dated Dec 29). No change made. Revert path if needed: `cua-driver kwin-capture off` (removes desktop entry + unloads helper; setting is read per-call, no restart needed). Desktop entry: `~/.local/share/applications/ai.cua.driver.desktop` (grants `org_kde_plasma_window_management`, `org_kde_kwin_keystate`, `org.kde.KWin.ScreenShot2`). |
| 4 | Desktop screenshot | **PASS** | `cua-driver call get_desktop_state` → decode `screenshot_png_b64` | Full display 4679×2259 (scale_factor 1.7), saved to `/var/srv/data/ai/cua-matrix/desktop-capture-20261230.png` (6.7 MB). Captured content: normal desktop — Brave windows (YouTube video, "Manything", AI storage docs), Bazzite Portal, Hermes. No sensitive content beyond a normal desktop screenshot. |
| 5 | Per-window capture (get_window_state) | **PASS** | `cua-driver call get_window_state '{"pid":7253,"window_id":3758096384,"display_only":true,"include_accessibility_tree":false}'` | Foreground Brave window captured 1455×790 (frame_scale 0.625), saved to `/var/srv/data/ai/cua-matrix/window-capture-brave-20261230.png` (638 KB). Minimized window (Bazzite Portal) correctly **refused** with `window_minimized` code — stale-image protection works. Note: `pid` is required; `display_only` requires `include_accessibility_tree:false`. |
| 6 | AT-SPI accessibility | **PASS** | `cua-driver call check_permissions`; `cua-driver doctor` | `atspi: true`, `wayland: true`, `x11: true`, `xsend_event: true`. AT-SPI bus reachable; tree reads available via `get_window_state` (not exercised to keep load light). |
| 7 | Input delivery (clicks/keys) | **BLOCKED (documented, not tested)** | `cua-driver describe click`; `cua-driver call health_report` | Not attempted per task constraints. Documented reality: Wayland portal input goes to compositor focus and **cannot target an unfocused window**; background clicks need virtual pointer (absent here — no wlroots virtual-pointer advertised). `health_report` says the RemoteDesktop portal/libei path is *reachable* (proxy check only; full handshake not exercised to avoid consent prompts) and the KWin helper provides verified target activation before focus-bound input. Net: input is **foreground-only** on this KDE host; RFC trycua/cua#3506 (target-addressed background input) is blocked upstream. KWin helper `.so` even contains an `InputGate` that restricts cua's own input to the named window. |
| 8 | health_report / doctor | **PASS** | `cua-driver doctor`; `cua-driver call health_report` | `overall: ok`. All checks pass: binary, platform (Bazzite x86_64), session, ax_capability, screen_capture_capability (KWin ScreenShot2 first, portal fallback), wayland_backend. macOS-only checks skipped. |
| 9 | KWin helper ↔ 0.88.0 compatibility | **PASS** | `strings ~/.local/share/kwin/effects/plugins/cua_kwin_target_helper.so`; `doctor` | Helper at `~/.local/share/kwin/effects/plugins/cua_kwin_target_helper.so` (117 KB, built 2026-12-29 12:34, GCC 16.2.1, Qt 6.12, links `libkwin.so.6`). Effect factory string embeds **`org.kde.kwin.EffectPluginFactory` 6.8.4** — exact ABI match with host KWin 6.8.4 (confirms the ABI-bound-to-6.8.4 fact). D-Bus service `org.cua.KWinTarget`; doctor reports "kwin helper: loaded (protocol 2), starts with KWin". |
| 10 | Extension dir contents | **PASS (with note)** | `ls -la ~/.cua-driver/ ~/.cua-driver/extensions/ ~/.cua-driver/packages/` | `~/.cua-driver/kwin-window-capture` is a 2-byte flag file containing `on` (not a dir). `extensions/` holds only `.locks/cua-perception.lock`. Package layout: `packages/current → releases/0.88.0-x86_64-unknown-linux-gnu/` containing `cua-driver` binary + `wayland-helper/` (install.sh, README, `winrects@cua` GNOME extension — not used on KDE). `config.json`: `{"max_image_dimension": 1456}`. No version mismatch found. |
| 11 | Daemon lifecycle | **PASS** | `cua-driver serve` / `cua-driver status` / `cua-driver stop` | Started/stopped cleanly; socket at `~/.cache/cua-driver/cua-driver.sock`. `sessions`/`config` require the daemon. |

## Experimental-status caveats

- KDE/KWin support in cua-driver is marked **Experimental** upstream.
- `kwin-capture` is off by default on every KWin release; it was already enabled on this host (Dec 29) via `cua-driver kwin-capture on`. It is reversible with `cua-driver kwin-capture off` and needs no restart either way.
- The KWin helper `.so` is **ABI-bound to KWin 6.8.4** (factory version string embedded in the binary). A KWin upgrade will likely require a matching driver/helper rebuild.

## Known boundaries

1. **Foreground-only input on KDE Wayland**: portal/libei input follows compositor focus; no target-addressed background input (RFC trycua/cua#3506 blocked). `delivery_mode:"foreground"` does activate→act→restore-focus, but raises the window.
2. **No virtual pointer**: compositor advertises no wlroots foreign-toplevel/virtual-pointer/screencopy capabilities; KWin ScreenShot2 + helper fill the capture role instead.
3. **Daemon required for `call`**: tools don't auto-start the daemon; `doctor`/`kwin-capture` work standalone.
4. **Minimized windows refuse capture** (stale-image protection); restore first if needed.
5. **RemoteDesktop portal injection is not guaranteed** by health_report — only proxy reachability is checked (deliberately, to avoid consent prompts).

## Reproduction

```bash
cua-driver --version && cua-driver --help
cua-driver doctor
cua-driver kwin-capture            # shows: on
cua-driver serve &                 # or background; stop with: cua-driver stop
cua-driver list_windows
cua-driver call check_permissions
cua-driver call health_report
cua-driver call get_desktop_state  # decode screenshot_png_b64 → PNG
cua-driver call get_window_state '{"pid":<pid>,"window_id":<id>,"display_only":true,"include_accessibility_tree":false}'
cua-driver stop
```

Artifacts: `/var/srv/data/ai/cua-matrix/desktop-capture-20261230.png`, `/var/srv/data/ai/cua-matrix/window-capture-brave-20261230.png`.