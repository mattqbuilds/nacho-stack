# Nacho media host — Phase 1 rollout

Status: 2026-12-25. Storage and firewall are applied and verified. Samba is
enabled/active and bound to `127.0.0.1:445` and `192.168.0.32:445`, with
`RequiresMountsFor=/var/srv/media` honored. `pdbedit -L` lists
`mediareader:992:` (pass), and `smbclient -L` lists `media` and `IPC$` (pass).
The authenticated write test was later confirmed `NT_STATUS_ACCESS_DENIED` after
the SELinux label fix; the earlier `BAD_NETWORK_NAME`/`LOGON_FAILURE` matrix is
historical. A read-only verification pass ran at 2026-12-25T16:19-07:00 on the
current boot (`uptime` 3d 15:28; no reboot occurred). `8081` was HTTP 200 with a
loopback listener; `8080` had no listener and returned `000` and was left
untouched. After the reboot, a post-reboot pass at 2026-12-25T16:34:04-07:00
(`uptime` 5 min) reported core OK but `8081` down (no listener/HTTP `000`); it
was not restarted or supervised. `8080` was up via `llama` pid `1845`/HTTP `200`,
with `strata-jarvis.service` in `activating (auto-restart)`/`Result: exit-code`;
it was not manually restarted or supervised. Diagnosis showed 8080 is served by
`llama-gemma.service` (pid `1845`), not by Strata; `strata runtime status` was
`stopped`, and `strata-jarvis.service` was a stale/broken wrapper looping with
`6/NOTCONFIGURED` after `launch-jarvis-primary: failed server_exited`. I added
`50-restart-no.conf` (`Restart=no`), then stopped and disabled
`strata-jarvis.service`; it is now `inactive (dead)`/`disabled`, and
`llama-gemma.service` remains active on 8080/HTTP `200`. No model switch or
8080 flap was performed. `/tmp/verify-post-reboot.sh` was missing after reboot,
recreated, and rerun (exit 0; `RESULT=OK_CORE` plus
`RESULT_NOTE=port_down_not_restarted_or_supervision_added`). See
"Post-reboot verification" and "Strata unit diagnosis/stabilization" below.

## Scope and constraints

- Keep `/dev/sda1` as the primary media drive.
- No formatting or repartitioning of any disk.
- Do not touch port `8081`, `llama service run`, NVIDIA/CUDA, or AI/model config.
- Do not configure the HP Ubuntu Server yet.
- Privileged operations were run locally; no password was requested, logged,
  echoed, stored, or printed.

## Firewall

Before (runtime and permanent):

```
services: dhcpv6-client samba-client ssh
ports: 1025-65535/udp 1025-65535/tcp
rich rules: (none)
```

After (runtime and permanent):

```
services: dhcpv6-client
ports: (none)
rich rules:
  rule family="ipv4" source address="192.168.0.0/24" port port="445" protocol="tcp" accept
```

The `nftables` chain `filter_IN_FedoraWorkstation_allow` contains:

```
ip6 daddr fe80::/64 udp dport 546 accept
ip saddr 192.168.0.0/24 tcp dport 445 accept
```

The high-port range `1025-65535` is absent. `samba-client` and `ssh` are
removed. `dhcpv6-client` is kept. The zone still has `forward: yes`, but kernel
forwarding is `0`; this was not changed. `445` is IPv4-LAN-only; no IPv6 445
rule exists. The processes on 8742/1716/5353/5355 remain, but inbound access
is blocked by this policy. 8081 remains loopback-only.

## Storage

`/etc/fstab` diff:

```diff
-UUID=97e8dae2-e403-46dd-99be-801ac62e5c1e  /mnt/nvme_data   ext4  defaults,noatime,nofail  0  2
-UUID=d9c7f843-e554-4fce-aea3-3ac471c98b72  /mnt/media       ext4  defaults,noatime,nofail  0  2
-UUID=35741e3c-e858-4504-a4ef-2ea35bea0c4d  /mnt/linux_data  ext4  defaults,noatime,nofail  0  2
+UUID=97e8dae2-e403-46dd-99be-801ac62e5c1e /var/srv/archive ext4 defaults,noatime,nofail,x-systemd.device-timeout=10s 0 2
+UUID=d9c7f843-e554-4fce-aea3-3ac471c98b72 /var/srv/media ext4 defaults,noatime,nofail,x-systemd.device-timeout=10s 0 2
+UUID=35741e3c-e858-4504-a4ef-2ea35bea0c4d /var/srv/data ext4 defaults,noatime,nofail,x-systemd.device-timeout=10s 0 2
```

Mount/df table:

```
/var/srv/media    /dev/sda1      ext4  458G   48K  435G   1%
/var/srv/data     /dev/sdb1      ext4  117G   32K  116G   1%
/var/srv/archive  /dev/nvme0n1p1 ext4  1.9T   36K  1.9T   1%
```

The old `/var/mnt/...` mountpoints are unmounted. `findmnt --verify` reports
one unrelated `/home` ordering error/warning (exit 1); all three `/var/srv`
mounts are present with the expected UUIDs/options.

The archive filesystem is `/dev/nvme0n1p1` (UUID
`97e8dae2-e403-46dd-99be-801ac62e5c1e`, unchanged from the earlier
`/dev/nvme1n1p1` note) and is mounted at `/var/srv/archive`. It was relabelled
to `LINUX_ARCHIVE` with `e2label`; the UUID is unchanged.

The empty duplicate top-level `/var/srv/media/{movies,music,tv}` directories
were removed with `rmdir` after confirming they were empty. The intended
library set remains:

```
/var/srv/media/media/{movies,tv,music}
```

`/var/srv/media/.media-ok` exists as a root-owned 0644 sentinel. A
`smb.service` drop-in at `/etc/systemd/system/smb.service.d/requires-media.conf`
contains `RequiresMountsFor=/var/srv/media`.

## Samba (enabled; account/listing pass; read-only write denial confirmed)

- Backup: `/etc/samba/smb.conf.phase1.bak.20261225T082521`
- Pre-bind config backup: `/etc/samba/smb.conf.phase1.bindbak.20261225T153520Z`
- Account: `mediareader` uid 992 gid 995, system account, nologin shell.
- ACLs on `/var/srv/media/media/{movies,tv,music}` only:
  `user:mediareader:r-x` and default `user:mediareader:r-x`.
- `/etc/samba/smb.conf` installed from the validated draft; `testparm` clean.
  The bind was tightened after the first check showed IPv6 listeners:
  `interfaces = 127.0.0.1 192.168.0.32`, `bind interfaces only = yes`.
- `smb` enabled/active; `RequiresMountsFor=/var/srv/media`; `Requires` includes
  `var-srv-media.mount`; the mount unit is active/mounted.
- `pdbedit -L` lists `mediareader:992:` (exit 0) — account pass; still true
  after the password reset.
- `smbclient -L 127.0.0.1 -U mediareader` lists `media` and `IPC$` — listing
  pass after the reset.
- Pre-reset write attempts (old password): `NT_STATUS_BAD_NETWORK_NAME` on the
  first attempt and `NT_STATUS_LOGON_FAILURE` on two later attempts. Neither is
  an access/write denial; historical only.
- Password reset: `sudo smbpasswd mediareader` prompted for the new password
  twice; no password was echoed or logged. `pdbedit -L` still shows
  `mediareader:992:`.
- Post-reset write attempt: `smbclient //127.0.0.1/media -U mediareader -c
  'put ...'` returned `tree connect failed: NT_STATUS_BAD_NETWORK_NAME`. That
  is a tree/share-name failure, not a write denial. The isolated command output
  is still needed to separate the `put` from the `-L` probe.
- `ls -la /var/srv/media/phase1-write-test.txt` and
  `/var/srv/media/media/phase1-write-test.txt` both report no such file; no
  stray SMB write.
- Post-label/restart verification: `smbclient //127.0.0.1/media -U mediareader
  -c 'ls'` lists `.`, `..`, `.media-ok`, and `media`; the `put` returns
  `NT_STATUS_ACCESS_DENIED opening remote file \phase1-write-test.txt`; no file
  at either path. The read-only denial is confirmed.
- Config recheck: `[media] path = /var/srv/media`, `read only = yes` (explicit;
  read-only is also the default), `valid users = mediareader`,
  `force user/group = mediareader`, `server min protocol = SMB2`,
  `interfaces = 127.0.0.1 192.168.0.32`, listeners only on those two IPv4
  addresses. The share definition was correct; the earlier tree failure was
  the unlabeled media path, resolved by the SELinux label fix/restart.
- Supplementary local filesystem write attempts as `mediareader`:
  `touch /var/srv/media/.phase1-write-test` and
  `touch /var/srv/media/media/movies/.phase1-write-test` both return
  `Permission denied`; no stray files. This is not the SMB read-only test.
- The SMB write denial is **confirmed**: the post-label/restart `put` returns
  `NT_STATUS_ACCESS_DENIED opening remote file \phase1-write-test.txt` and no
  file is created. The isolated matrix above is superseded by this
  default-protocol result.

### Activation / verification output

```
$ sudo systemctl enable --now smb
Created symlink '/etc/systemd/system/multi-user.target.wants/smb.service' -> '/usr/lib/systemd/system/smb.service'.
$ systemctl is-enabled smb; systemctl is-active smb
enabled
active
$ systemctl show smb -p RequiresMountsFor -p Requires
Requires=system.slice -.mount sysinit.target var.mount var-srv-media.mount
RequiresMountsFor=/var/srv/media
$ systemctl show var-srv-media.mount -p ActiveState -p SubState
ActiveState=active
SubState=mounted
$ sudo pdbedit -L
mediareader:992:
$ smbclient -L 127.0.0.1 -U mediareader -N
session setup failed: NT_STATUS_LOGON_FAILURE
$ ss -tlnp | grep ':445'
LISTEN 0 50 127.0.0.1:445 0.0.0.0:*
LISTEN 0 50 192.168.0.32:445 0.0.0.0:*
```

User-local SMB results (from the session):

```
$ smbclient -L 127.0.0.1 -U mediareader
Password for [WORKGROUP\mediareader]:

        Sharename       Type      Comment
        ---------       ----      -------
        media           Disk
        IPC$            IPC       IPC Service (Nacho Media)
SMB1 disabled -- no workgroup available

$ smbclient //127.0.0.1/media -U mediareader -c 'put /tmp/phase1-smb-write-test.txt phase1-write-test.txt'
Password for [WORKGROUP\mediareader]:
tree connect failed: NT_STATUS_BAD_NETWORK_NAME

$ smbclient //127.0.0.1/media -U mediareader -c 'put /tmp/phase1-smb-write-test.txt phase1-write-test.txt'
Password for [WORKGROUP\mediareader]:
session setup failed: NT_STATUS_LOGON_FAILURE

$ smbclient //127.0.0.1/media -U mediareader -c 'put /tmp/phase1-smb-write-test.txt phase1-write-test.txt'
Password for [WORKGROUP\mediareader]:
session setup failed: NT_STATUS_LOGON_FAILURE
```

The first listing confirms `media`; the pre-reset write attempts returned
tree/auth errors, not a write denial.

Post-reset / password-reset re-test:

```
$ sudo smbpasswd mediareader
[sudo] password for nacho:
New SMB password:
Retype new SMB password:
$ sudo pdbedit -L
mediareader:992:
$ smbclient -L 127.0.0.1 -U mediareader
Password for [WORKGROUP\mediareader]:

        Sharename       Type      Comment
        ---------       ----      -------
        media           Disk
        IPC$            IPC       IPC Service (Nacho Media)
SMB1 disabled -- no workgroup available
$ smbclient //127.0.0.1/media -U mediareader -c 'put /tmp/phase1-smb-write-test.txt phase1-write-test.txt'
Password for [WORKGROUP\mediareader]:
tree connect failed: NT_STATUS_BAD_NETWORK_NAME
$ ls -la /var/srv/media/phase1-write-test.txt
ls: cannot access '/var/srv/media/phase1-write-test.txt': No such file or directory
$ ls -la /var/srv/media/media/phase1-write-test.txt
ls: cannot access '/var/srv/media/media/phase1-write-test.txt': No such file or directory
```

The listing pass is real; the write still returned a tree error. The `ls` is
negative for both candidate share roots; no stray file. The isolated `ls` and
SMB3/LAN-IP attempts below are needed.

The bind was changed from `lo enp7s0` to the two IPv4 addresses after the first
check showed Samba also listening on IPv6 loopback/link-local addresses.
`testparm` is clean and `smb` was restarted. The pre-bind config is backed up.

### Final verification (completed)

After the SELinux label fix and `sudo systemctl restart smb`:

```
$ smbclient //127.0.0.1/media -U mediareader -c 'ls'
Password for [WORKGROUP\mediareader]:
  .                                   D        0  Fri Dec 25 08:24:51 2026
  ..                                  D        0  Fri Dec 25 08:24:51 2026
  .media-ok                           H        0  Fri Dec 25 08:24:51 2026
  media                               D        0  Thu Dec 24 19:48:20 2026

                479597204 blocks of size 1024. 455161448 blocks available
$ smbclient //127.0.0.1/media -U mediareader -c 'put /tmp/phase1-smb-write-test.txt phase1-write-test.txt'
Password for [WORKGROUP\mediareader]:
NT_STATUS_ACCESS_DENIED opening remote file \phase1-write-test.txt
$ ls -la /var/srv/media/phase1-write-test.txt /var/srv/media/media/phase1-write-test.txt
ls: cannot access '/var/srv/media/phase1-write-test.txt': No such file or directory
ls: cannot access '/var/srv/media/media/phase1-write-test.txt': No such file or directory
```

The `ls` succeeds; the write is denied; no file is created. The read-only
policy is verified. The isolated matrix above is superseded by this
default-protocol result. No reboot.

## SELinux label fix (applied)

Root cause: `/var/srv/media` and its contents were `unlabeled_t`; `smbd_t`
could not access them. The `semanage` rule was absent.

- `semanage fcontext -a -t samba_share_t '/var/srv/media(/.*)?'` (or `-m` if
  already defined); no existing rule was found.
- `restorecon -RFv /var/srv/media` relabeled:
  `/var/srv/media`, `/var/srv/media/lost+found`,
  `/var/srv/media/.media-ok`, `/var/srv/media/media`,
  `/var/srv/media/media/movies`, `/var/srv/media/media/music`,
  `/var/srv/media/media/tv`.
- `ls -Zd` now shows `system_u:object_r:samba_share_t:s0` for the root and
  those subtrees.
- `matchpathcon -V /var/srv/media` -> `/var/srv/media verified.`
- `smbd` remains `system_u:system_r:smbd_t:s0`.

Read-only config: `[media]` has `path=/var/srv/media`, `read only=yes`
(duplicate line), `valid users`/`force user`/`force group=mediareader`,
`create mask=0644`, and `veto files`; no edit is needed. `testparm` omits
`read only` because it is the default/omitted, not because it is missing.

Restart completed; final verification above confirms `ls` works and the write
returns `NT_STATUS_ACCESS_DENIED` with no file. The read-only policy is
verified. Do not change the share to writable. If a future `ls` fails with an
SELinux denial, check `journalctl -u smb`/AVC; do not disable SELinux.

## Preservation checks

- `http://127.0.0.1:8081/v1/models` returns HTTP 200; the two listed models are
  unloaded (NemoChonk-Nano-95B-A7B-Preview-MXFP4, Gemma 4 12B QAT).
- Both GPUs are present: RTX 3060 Ti (0) and RTX 3060 (1), driver 620.85.02.
- `/var/srv/{media,data,archive}` and `/var/srv/media/.media-ok` are intact.
- After the `smb` restart, `http://127.0.0.1:8081/v1/models` remains 200; both
  GPUs are present (RTX 3060 Ti 0, RTX 3060 1), driver 620.85.02;
  `/var/srv/media` remains mounted from `/dev/sda1` ext4; `smb` is active; no
  stray write file. `8080` returned `000` (not the doc's target; flag it if
  Strata was expected there).
- The only failed systemd unit is `logrotate.service`; it is unrelated to this
  rollout and was not modified. Bazzite itself is running.
- No reboot was run.

## Rollback / backups

- `/etc/fstab.phase1.bak.20261225T082333` — pre-edit fstab.
- `/etc/samba/smb.conf.phase1.bak.20261225T082521` — pre-install Samba config.
- `/etc/samba/smb.conf.phase1.bindbak.20261225T153520Z` — pre-bind Samba config.
- SELinux fcontext rule: `/var/srv/media(/.*)? -> samba_share_t`. Revert with
  `sudo semanage fcontext -d '/var/srv/media(/.*)?'` and
  `sudo restorecon -RFv /var/srv/media` (returns to the default `var_t`, not
  the original unlabeled_t).
- Firewall snapshots: `~/.hermes/cache/scratch/firewall-before-*` and
  `firewall-after-*`; nft capture: `nft-after-*`.

To revert storage, restore the fstab backup, `systemctl daemon-reload`, and
remount `/var/mnt/{media,linux_data,nvme_data}`. To revert Samba, restore the
smb.conf backup and stop/disable `smb`; the `mediareader` account and ACLs can
be removed if desired. Firewall rollback is re-adding the removed rules from
the before snapshot.

## Verification pass — 2026-12-25T16:19-07:00 (current boot; no reboot observed)

Requested as a post-reboot pass, but `uptime` at the start was `3 days, 15:28`; no reboot occurred during this pass. This is a current-boot read-only verification. `/tmp/verify-post-reboot.sh` was created and run; it exited 0 with `RESULT=OK`.

| Mount | Source | Filesystem/options | Sentinel/status |
|---|---|---|---|
| `/var/srv/media` | `/dev/sda1` | ext4 `rw,noatime,seclabel` | `/var/srv/media/.media-ok` exists (root-owned 0644) |
| `/var/srv/data` | `/dev/sdb1` | ext4 `rw,noatime,seclabel` | — |
| `/var/srv/archive` | `/dev/nvme0n1p1` | ext4 `rw,noatime,seclabel` | — |

`findmnt --verify`: `0 parse errors, 1 error, 1 warning` (exit 1):
- `/home`: wrong order (`/var/home` specified before `/var`) and non-canonical target path. This is unrelated to `/var/srv`; `/etc/fstab` was not modified.

Samba and firewall:
- `systemctl is-enabled smb` -> `enabled`; `is-active` -> `active`.
- `RequiresMountsFor=/var/srv/media`; `/etc/systemd/system/smb.service.d/requires-media.conf` is present.
- `ss -tlnp | grep ':445'` shows only `127.0.0.1:445` and `192.168.0.32:445`; no `0.0.0.0` listener.
- Firewall rich rules: only `rule family="ipv4" source address="192.168.0.0/24" port port="445" protocol="tcp" accept`; no `1025-65535` range.
- `systemctl --failed`: only `logrotate.service` (unrelated; not modified).

GPUs and AI endpoints:
- RTX 3060 Ti (0): 3738/8192 MiB, driver `620.85.02`.
- RTX 3060 (1): 72/12288 MiB, driver `620.85.02`.
- `127.0.0.1:8081` listener: `llama` pid `658198`; `GET /v1/models` -> HTTP `200`.
- `127.0.0.1:8080`: no listener; `GET /v1/models` -> HTTP `000`.
- No reboot occurred, so `8081` did not drop across a reboot; it remained up. `8081` is not supervised by a systemd unit. `8080` was not launched, restarted, stopped, or otherwise touched; it remains down/no listener.
- No AI/model configs were edited; no inference service was restarted or supervised.

Interactive TTY items still pending:
- `sudo pdbedit -L` and an authenticated `smbclient` listing/write were not re-run in this pass (password/TTY prompt). The prior authenticated write denial (`NT_STATUS_ACCESS_DENIED`) and no-file result remain documented in the Samba section.
- The `findmnt --verify` `/home` ordering error/warning is a separate system path issue; it was not fixed under this scope.

Preservation: mounts, `.media-ok`, `smb` enabled/active, the two 445 binds, the LAN-only 445 firewall rule, and both GPU drivers are intact. No AI configs were edited and no inference service was restarted.

## Post-reboot verification — 2026-12-25T16:34:04-07:00 (reboot completed)

The host was rebooted by the user outside the agent; `uptime` at the start was
`5 min`. `/tmp/verify-post-reboot.sh` was absent after the reboot (`/tmp` was
cleared), so it was recreated and run. The final run exited `0` with
`RESULT=OK_CORE` and
`RESULT_NOTE=port_down_not_restarted_or_supervision_added`. An initial run
failed only because the script's GPU CSV parser did not trim the driver field;
the parser was fixed and the rerun passed. No service was started, restarted,
or supervised by this pass.

| Mount | Source | UUID | Filesystem/options | Sentinel/status |
|---|---|---|---|---|
| `/var/srv/media` | `/dev/sda1` | `d9c7f843-e554-4fce-aea3-3ac471c98b72` | ext4 `rw,noatime,seclabel` | `/var/srv/media/.media-ok` exists |
| `/var/srv/data` | `/dev/sdb1` | `35741e3c-e858-4504-a4ef-2ea35bea0c4d` | ext4 `rw,noatime,seclabel` | — |
| `/var/srv/archive` | `/dev/nvme0n1p1` | `97e8dae2-e403-46dd-99be-801ac62e5c1e` | ext4 `rw,noatime,seclabel` | — |

The device-node names for data/archive differ from the pre-reboot note
(`/dev/sdb1` and `/dev/nvme0n1p1` now); the fstab uses UUIDs, and the mounted
UUIDs/options are correct. `/var/srv/media/.media-ok` is present; data/archive
have no sentinel (only media has a required marker).

`findmnt --verify`: `0 parse errors, 1 error, 1 warning` (exit 1):
- `/home`: wrong order (`/var/home` specified before `/var`) and non-canonical
  target path. Unrelated to `/var/srv`; `/etc/fstab` was not modified.

Samba and firewall:
- `systemctl is-enabled smb` -> `enabled`; `is-active` -> `active`.
- `RequiresMountsFor=/var/srv/media`; `/etc/systemd/system/smb.service.d/requires-media.conf` is present.
- `ss -tlnp | grep ':445'` shows only `192.168.0.32:445` and `127.0.0.1:445`; no wildcard listener.
- Firewall rich rules: only `rule family="ipv4" source address="192.168.0.0/24" port port="445" protocol="tcp" accept`; no `1025-65535` range.
- `systemctl --failed`: none.

GPUs and AI endpoints:
- RTX 3060 Ti (0): 2678/8192 MiB, driver `620.85.02`.
- RTX 3060 (1): 69/12288 MiB, driver `620.85.02`.
- `127.0.0.1:8081`: no listener; `GET /v1/models` -> HTTP `000`; down. It was not restarted or supervised.
- `127.0.0.1:8080`: `llama` pid `1845` listener; `GET /v1/models` -> HTTP `200`. It is served by `llama-gemma.service` (active/running since 16:29:05), not by `strata-jarvis.service`; the Strata unit was a separate broken wrapper looping with `6/NOTCONFIGURED`. It was not manually restarted, launched, stopped, or supervised by this pass.

No AI/model configs were edited; no inference service was manually restarted or
supervised. `8081` remains down/unmanaged. After diagnosis,
`strata-jarvis.service` was stopped/disabled with a `Restart=no` drop-in; it is
`inactive (dead)`/`disabled`. `llama-gemma.service` remains active on 8080/HTTP
`200`, and `llama-gemma-watch.timer` is active. The Strata unit is available
only for a deliberate failover (stop `llama-gemma`, then start Strata); it was
not made active or switched in.

Interactive TTY items still pending:
- `sudo pdbedit -L` and an authenticated `smbclient` listing/write were not re-run in this pass (password/TTY prompt). The prior authenticated write denial (`NT_STATUS_ACCESS_DENIED`) and no-file result remain documented in the Samba section.
- The `findmnt --verify` `/home` ordering error/warning is a separate system path issue; it was not fixed under this scope.

Preservation: mounts, `.media-ok`, `smb` enabled/active, the two 445 binds, the LAN-only 445 firewall rule, and both GPU drivers are intact. No AI configs were edited and no inference service was manually restarted or supervised. `8081` is down/unmanaged; `8080` is up via `llama-gemma.service`, with `strata-jarvis.service` inactive/disabled and a `Restart=no` drop-in.

## Strata unit diagnosis/stabilization — 2026-12-25T16:42-07:00

Inspection:
- `strata-jarvis.service` is `Type=oneshot`, `RemainAfterExit=yes`, `Restart=on-failure`, `RestartSec=30s`; `ExecStart=/var/home/nacho/.local/bin/strata runtime start --profile launch-jarvis-primary --wait 600`.
- Journal: `strata[PID]: launch-jarvis-primary: failed server_exited`, then `Main process exited, code=exited, status=6/NOTCONFIGURED`; `systemctl show` reported `Result=exit-code`, `ExecMainStatus=6`.
- `strata runtime status --profile launch-jarvis-primary --json` returned `{"state":"stopped"}`. No Strata server process was running; the engine log mtime was `2026-12-24T19:43` (stale), not the current loop.
- `ss -tlnp` showed only `127.0.0.1:8080` owned by `llama` pid `1845`, cgroup `.../llama-gemma.service`; `llama-gemma.service` was active/running since 16:29:05. There was no second 8080 listener; PID `1845` is not orphaned from Strata — it belongs to `llama-gemma.service`.
- 8080 returned HTTP `200`; `llama-gemma-watch.timer` was active and its watch service exited successfully.
- 8081 had no listener and returned HTTP `000`.

Conclusion: `strata-jarvis.service` is a stale/broken wrapper, not the 8080 listener. Running it while `llama-gemma.service` owns 8080 causes the `server_exited`/6 loop. The stable state is llama/gemma on 8080 with Strata stopped/disabled.

Fix:
- Added `/var/home/nacho/.config/systemd/user/strata-jarvis.service.d/50-restart-no.conf`:
```
[Service]
Restart=no
```
- Ran `systemctl --user daemon-reload`, `systemctl --user stop strata-jarvis.service`, and `systemctl --user disable strata-jarvis.service`.
- `strata-jarvis.service` is now `inactive (dead)`, `disabled`, `Restart=no`, `Result=success`; no auto-restart. `reset-failed` returned "Unit not loaded" after disable/stop; the unit is inactive/success and `systemctl --user --failed` shows only the unrelated `app-nvidia-settings-load@autostart.service` failure. `systemctl --failed` (system) remains empty.
- `llama-gemma.service` remains active/running pid `1845`; 8080 returns HTTP `200`; `llama-gemma-watch.timer` is active.
- Did not restart/switch Strata or llama; no 8080 flap; no AI/config edits.
- If Strata is intended primary, use a deliberate failover: stop `llama-gemma`, then start Strata; that flips 8080 and should be tested separately. Current stable choice: llama/gemma with Strata disabled.

8081 remains down/unmanaged; no unit was added because there is no recorded 8081 command/model.