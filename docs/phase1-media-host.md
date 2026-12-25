# Nacho media host — Phase 1 rollout

Status: 2026-12-25. Storage and firewall are applied and verified. Samba is
enabled/active and bound to `127.0.0.1:445` and `192.168.0.32:445`, with
`RequiresMountsFor=/var/srv/media` honored. `pdbedit -L` now lists
`mediareader:992:` (pass). The SMB listing/read-only write test is blocked at
the password prompt: the agent must not handle the password, so the
authenticated commands must be run by the user locally. The bind/firewall/
mount/8081/GPU checks pass. No reboot was run.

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
/var/srv/data     /dev/sdc1      ext4  117G   32K  116G   1%
/var/srv/archive  /dev/nvme1n1p1 ext4  1.9T   36K  1.9T   1%
```

The old `/var/mnt/...` mountpoints are unmounted. `findmnt --verify` passes.

NVMe `/dev/nvme1n1p1` was relabelled to `LINUX_ARCHIVE` with `e2label`; its
UUID is unchanged (`97e8dae2-e403-46dd-99be-801ac62e5c1e`), and it remains
mounted at `/var/srv/archive`.

The empty duplicate top-level `/var/srv/media/{movies,music,tv}` directories
were removed with `rmdir` after confirming they were empty. The intended
library set remains:

```
/var/srv/media/media/{movies,tv,music}
```

`/var/srv/media/.media-ok` exists as a root-owned 0644 sentinel. A
`smb.service` drop-in at `/etc/systemd/system/smb.service.d/requires-media.conf`
contains `RequiresMountsFor=/var/srv/media`.

## Samba (enabled; authentication blocked)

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
- `pdbedit -L` lists `mediareader:992:` (exit 0) — account pass.
- `smbclient -L 127.0.0.1 -U mediareader -N` (no password supplied) returns
  `NT_STATUS_LOGON_FAILURE`; that is expected without a credential. The agent
  must not ask for/log the password, so the authenticated listing and write test
  are pending the user's local `smbclient` run. The a7f5ac6 blocker note is
  superseded for the account listing; the SMB auth step remains pending.
- Supplementary local filesystem write attempts as `mediareader`:
  `touch /var/srv/media/.phase1-write-test` and
  `touch /var/srv/media/media/movies/.phase1-write-test` both return
  `Permission denied`; no stray files. This is not the SMB read-only test.
- The SMB read-only write test against `//127.0.0.1/media` has not been run
  because the agent cannot authenticate without the password; it is pending the
  user-local authenticated command below.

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

The bind was changed from `lo enp7s0` to the two IPv4 addresses after the first
check showed Samba also listening on IPv6 loopback/link-local addresses.
`testparm` is clean and `smb` was restarted. The pre-bind config is backed up.

### Next step (user-local authenticated check)

Run these in your own terminal, typing the password at the prompt (do not paste
it here):

```
smbclient -L 127.0.0.1 -U mediareader
smbclient //127.0.0.1/media -U mediareader -c 'put /tmp/phase1-smb-write-test.txt phase1-write-test.txt'
```

Expected: the first lists `media`; the second reports a write denial
(`NT_STATUS_ACCESS_DENIED` / `Permission denied`) and leaves no
`phase1-write-test.txt`. Paste the outputs (no password); I will update this doc,
commit, and push. No reboot.

## Preservation checks

- `http://127.0.0.1:8081/v1/models` returns HTTP 200; the two listed models are
  unloaded (NemoChonk-Nano-95B-A7B-Preview-MXFP4, Gemma 4 12B QAT).
- Both GPUs are present: RTX 3060 Ti (0) and RTX 3060 (1), driver 620.85.02.
- `/var/srv/{media,data,archive}` and `/var/srv/media/.media-ok` are intact.
- The only failed systemd unit is `logrotate.service`; it is unrelated to this
  rollout and was not modified. Bazzite itself is running.
- No reboot was run.

## Rollback / backups

- `/etc/fstab.phase1.bak.20261225T082333` — pre-edit fstab.
- `/etc/samba/smb.conf.phase1.bak.20261225T082521` — pre-install Samba config.
- `/etc/samba/smb.conf.phase1.bindbak.20261225T153520Z` — pre-bind Samba config.
- Firewall snapshots: `~/.hermes/cache/scratch/firewall-before-*` and
  `firewall-after-*`; nft capture: `nft-after-*`.

To revert storage, restore the fstab backup, `systemctl daemon-reload`, and
remount `/var/mnt/{media,linux_data,nvme_data}`. To revert Samba, restore the
smb.conf backup and stop/disable `smb`; the `mediareader` account and ACLs can
be removed if desired. Firewall rollback is re-adding the removed rules from the
before snapshot.