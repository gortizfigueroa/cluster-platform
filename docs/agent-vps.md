# Agent VPS baseline

## Scope and approved baseline

This runbook covers the initial host baseline for the automation agent VPS at `200.234.83.86` / `2001:1600:18:211::cf`. It does not cover Kubernetes, GitHub workflows, DNS, application credentials, or agent runtimes. For the subsequent orchestration runtime, see [Agent orchestration runtime](agent-orchestration.md).

The approved host is Ubuntu 26.04 LTS. Do not reinstall or replace it to match an older planning document. Stop and request approval if the preflight finds a different release or unexpected existing configuration.

The initial read-only preflight on 2026-12-22 found:

- Ubuntu 26.04 LTS, kernel `7.0.0-14-generic`, 2 vCPUs, 1.9 GiB RAM, and 36 GiB available root disk.
- No active swap, UFW inactive, and no `agent` account.
- SSH on TCP port 22 over IPv4 and IPv6; public-key authentication enabled, password and keyboard-interactive authentication disabled.
- Only SSH listening publicly; other listeners were loopback-only or link-local.
- `ubuntu` as the root-capable administrative account.
- Expected pre-creation error: `id: 'agent': no such user`.

No configuration drift was observed during the implementation preflight.

## Secure SSH access

Keep the administrative private key and pinned public host keys outside this repository. Never paste private key contents, credentials, or session transcripts containing them into this runbook or a chat.

The approved VPS ED25519 host-key fingerprint is:

```text
SHA256:LHtL+nYsSzRK3D0htLK6Xuga4yLVmqyXqA1gepEXLfs
```

This key was pinned after explicit trust-on-first-use approval because the provider console did not expose an independent fingerprint. Investigate before proceeding if the host presents a different key.

Set the following local Bash variables, replacing only the two absolute paths with your operator-specific locations:

```bash
export VPS_HOST=200.234.83.86
export VPS_IPV6=2001:1600:18:211::cf
export VPS_USER=ubuntu
export VPS_PORT=22
export VPS_KEY=/absolute/path/outside/repository/administrative_key
export VPS_KNOWN_HOSTS=/absolute/path/outside/repository/known_hosts

SSH=(
  ssh
  -i "$VPS_KEY"
  -p "$VPS_PORT"
  -o BatchMode=yes
  -o IdentitiesOnly=yes
  -o StrictHostKeyChecking=yes
  -o UpdateHostKeys=no
  -o UserKnownHostsFile="$VPS_KNOWN_HOSTS"
  -o GlobalKnownHostsFile=/dev/null
  -o PasswordAuthentication=no
  -o KbdInteractiveAuthentication=no
  -o ConnectTimeout=10
)

ssh-keygen -lf "$VPS_KNOWN_HOSTS"
"${SSH[@]}" "$VPS_USER@$VPS_HOST" id
"${SSH[@]}" "$VPS_USER@$VPS_IPV6" id
```

Both connections must return `uid=1000(ubuntu)` and use the pinned host key. Do not disable strict host-key checking or enable interactive authentication as a workaround.

## Preflight

Run these read-only checks before every baseline phase:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" '
  set -e
  uname -a
  cat /etc/os-release
  nproc
  free -h
  swapon --show
  df -h /
  sudo -n ufw status verbose
  id agent || true
  sudo -n sshd -T | grep -E "^(port|permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication|authenticationmethods) "
  sudo -n ss -tulpen
'
```

Compare the result with the approved baseline and stop on unexpected drift. Preserve exact stderr for every failed required check.

## Runtime identity

Create `agent` only if it is absent. The account has a home directory and shell for administrative impersonation, but its password is locked and no direct SSH authorized-keys file is created.

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" '
  set -e
  if ! id agent >/dev/null 2>&1; then
    sudo useradd --create-home --user-group --shell /bin/bash agent
  fi
  sudo passwd -l agent
'
```

Verify the privilege boundary:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" '
  set -e
  id agent
  groups=$(id -nG agent)
  printf "%s\n" "$groups"
  if printf "%s\n" "$groups" | grep -Eq "(^| )(sudo|adm|docker|lxd|root|wheel)( |$)"; then
    printf "Unexpected privileged group membership\n" >&2
    exit 1
  fi
  password_status=$(sudo passwd -S agent)
  printf "%s\n" "$password_status"
  printf "%s\n" "$password_status" | grep -q "^agent L "
  sudo -iu agent -- id
  sudo -iu agent -- pwd
  sudo -iu agent -- test -w /home/agent
  if sudo -u agent sudo -n true; then
    printf "Unexpected agent sudo authorization\n" >&2
    exit 1
  else
    rc=$?
    printf "Expected agent sudo denial exit=%s\n" "$rc"
  fi
  test ! -e /home/agent/.ssh/authorized_keys
  sudo sshd -T | grep -E "^(port|permitrootlogin|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication|authenticationmethods) "
'
```

Expected results:

- `id agent` shows only the `agent` primary group; the script rejects supplementary administrative or root-equivalent groups (`sudo`, `adm`, `docker`, `lxd`, `root`, or `wheel`).
- `sudo passwd -S agent` reports a locked password and the script asserts the `L` status.
- `sudo -iu agent -- id` succeeds, `pwd` returns `/home/agent`, and the home directory is writable by `agent`.
- `sudo -u agent sudo -n true` emits the sudo denial and returns exit `1`; any successful invocation fails the check. The informational `sudo -l -U agent` command is not used as an authorization test because its exit status can be misleading.
- No direct runtime SSH authorized-keys file exists, and effective SSH settings remain public-key-only on port 22.

Observed during implementation on 2026-12-22:

```text
uid=1001(agent) gid=1001(agent) groups=1001(agent)
agent L 2026-12-22 0 99999 7 -1
/home/agent
sudo: I'm sorry agent. I'm afraid I can't do that
Expected agent sudo denial exit=1
```

The effective SSH settings after creation remained `port 22`, `permitrootlogin prohibit-password`, `pubkeyauthentication yes`, `passwordauthentication no`, and `kbdinteractiveauthentication no`. No SSH server configuration was edited.

If rollback is needed **before later agent phases store data or credentials**, remove only the newly created account after confirming no operator data needs retention:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo userdel -r agent'
```

Do not automatically remove `agent` after later phases; its workspaces and credentials may then contain required data.

## Persistent swap

The backing file is `/swapfile.agent`. The procedure refuses to overwrite an existing file or conflicting `fstab` entry. It creates a root-only 4 GiB swapfile, enables it, and adds one persistent entry. It requires at least 5 GiB free on `/` before allocation.

Back up `/etc/fstab`, then run the idempotent setup as root:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo bash -s' <<'REMOTE'
set -euo pipefail

swap_file=/swapfile.agent
backup="/etc/fstab.agent-vps-backup-$(date -u +%Y%m%dT%H%M%SZ)"
cp -a /etc/fstab "$backup"
printf 'fstab_backup=%s\n' "$backup"

available_kb=$(df -P / | awk 'NR == 2 {print $4}')
if [ "$available_kb" -lt 5242880 ]; then
  printf 'Insufficient free disk for swap: %s KiB available\n' "$available_kb" >&2
  exit 1
fi

if ! swapon --show=NAME --noheadings | grep -Fxq "$swap_file"; then
  if [ -e "$swap_file" ] || [ -L "$swap_file" ] || awk '$1 == "/swapfile.agent" { found=1 } END { exit !found }' /etc/fstab; then
    printf 'Refusing to overwrite an existing swapfile or fstab entry\n' >&2
    exit 1
  fi

  install -m 0600 /dev/null "$swap_file"
  fallocate -l 4G "$swap_file"
  chmod 600 "$swap_file"
  mkswap "$swap_file"
  swapon "$swap_file"
fi

if ! awk '$1 == "/swapfile.agent" && $2 == "none" && $3 == "swap" { found=1 } END { exit !found }' /etc/fstab; then
  printf '/swapfile.agent none swap sw 0 0\n' >> /etc/fstab
fi

systemctl daemon-reload
stat -c '%a %U:%G %n' "$swap_file"
swapon --show
findmnt --verify
REMOTE
```

Record the printed backup path. Verify the resulting state without rebooting:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo bash -s' <<'REMOTE'
set -euo pipefail
stat -c '%a %U:%G %n' /swapfile.agent
swapon --show
free -h
findmnt --verify
test "$(stat -c '%a' /swapfile.agent)" = 600
test "$(stat -c '%U:%G' /swapfile.agent)" = root:root
test "$(awk '$1 == "/swapfile.agent" && $3 == "swap" { count++ } END { print count+0 }' /etc/fstab)" = 1
REMOTE
```

The swapfile must be mode `0600`, owned by `root:root`, active at 4 GiB, and referenced exactly once in `/etc/fstab`. Run `findmnt --verify` as root; its regular-file-source warning for a swapfile is expected, while zero parse errors and zero errors are required. Actual reactivation is verified only after a later routine reboot; do not reboot solely for this phase.

Observed during implementation on 2026-12-22:

```text
fstab_backup=/etc/fstab.agent-vps-backup-20261222T200233Z
600 root:root /swapfile.agent
/swapfile.agent file   4G   0B   -1
Swap:          4.0Gi          0B      4.0Gi
0 parse errors, 0 errors, 1 warning
```

The warning was `non-bind mount source /swapfile.agent is a directory or regular file`; systemd was reloaded before the final check.

If setup fails before later phases, inspect the printed backup and current swap state. To roll back only this new swapfile:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo bash -s' <<'REMOTE'
set -euo pipefail
swapoff /swapfile.agent
sed -i '\|^/swapfile.agent none swap sw 0 0$|d' /etc/fstab
rm -f /swapfile.agent
findmnt --verify
REMOTE
```

Do not run that rollback if the file or entry was pre-existing or if later phases depend on it.

## Host firewall

Stage UFW while it is still inactive. Preserve the existing inactive-state evidence, confirm IPv6 is enabled, and allow the effective SSH port before activating anything:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo bash -s' <<'REMOTE'
set -euo pipefail

ufw status verbose
sshd -T | grep -E "^(port|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication) "
grep -E "^IPV6=yes$" /etc/default/ufw
test "$(sshd -T | awk '$1 == "port" { print $2 }')" = 22
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment 'SSH administration'
ufw status verbose
ufw show added
REMOTE
```

Inspect the staged rules before activation. They must include TCP port 22 for both IPv4 and IPv6, default incoming deny, and default outgoing allow. If IPv6 is not already enabled, stop and request a separate reviewed change rather than editing it implicitly.

Obtain explicit owner confirmation immediately before activation. Keep a root-capable administrative session open throughout activation and verification. In that retained session, run:

```bash
sudo ufw --force enable
sudo ufw status verbose
```

Then, from separate fresh local SSH connections, verify both address families:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" id
"${SSH[@]}" "$VPS_USER@$VPS_IPV6" id
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo ufw status verbose'
```

If a fresh connection fails, do not retry with weakened SSH settings. In the retained root-capable session, restore the prior reachable inactive state and record the exact error:

```bash
sudo ufw --force disable
sudo ufw status verbose
```

Staged rules may remain in UFW's configuration while disabled; they cannot filter traffic until UFW is enabled again. Do not reset unrelated firewall configuration.

Observed activation on 2026-12-22:

```text
Firewall is active and enabled on system startup
Status: active
Default: deny (incoming), allow (outgoing), disabled (routed)
22/tcp                     ALLOW IN    Anywhere                   # SSH administration
22/tcp (v6)                ALLOW IN    Anywhere (v6)              # SSH administration
```

Fresh strict-host-key, key-only SSH connections returned `uid=1000(ubuntu)` over both IPv4 and IPv6. No rollback was required; the retained root recovery session was closed after verification.

After the next routine VPS reboot, run these checks without triggering a reboot:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" id
"${SSH[@]}" "$VPS_USER@$VPS_IPV6" id
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo ufw status verbose'
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'swapon --show && free -h'
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo findmnt --verify'
```

## Phase evidence

Final Phase 1 host verification results from 2026-12-22:

| Check | Result | Evidence / exact error |
|---|---|---|
| Approved OS and resources | PASS | Ubuntu 26.04 LTS; kernel `7.0.0-14-generic`; 2 vCPUs; 1.9 GiB RAM; 36 GiB available root disk |
| `agent` identity and no sudo/root-equivalent groups | PASS | `uid=1001(agent) gid=1001(agent) groups=1001(agent)`; locked password; no authorized-keys file; actual sudo attempt denied with `sudo: I'm sorry agent. I'm afraid I can't do that` and exit `1` |
| Effective public-key-only SSH settings | PASS | `port 22`; `permitrootlogin prohibit-password`; `pubkeyauthentication yes`; `passwordauthentication no`; `kbdinteractiveauthentication no` |
| Swap file mode, ownership, capacity, and `fstab` entry | PASS | `600 root:root /swapfile.agent`; `4G` active; `Swap: 4.0Gi`; one `fstab` entry; `findmnt --verify` reported zero errors and the documented regular-file-source warning |
| UFW defaults and IPv4/IPv6 SSH rules | PASS | Active; default incoming deny/outgoing allow; `22/tcp ALLOW IN Anywhere` and `22/tcp (v6) ALLOW IN Anywhere (v6)` |
| Fresh IPv4 SSH connection | PASS | `uid=1000(ubuntu) gid=1000(ubuntu) groups=1000(ubuntu),4(adm),24(cdrom),27(sudo),30(dip),102(lxd)` |
| Fresh IPv6 SSH connection | PASS | `uid=1000(ubuntu) gid=1000(ubuntu) groups=1000(ubuntu),4(adm),24(cdrom),27(sudo),30(dip),102(lxd)` |
| Repository validation | PASS | 11 unit tests passed; `python3 scripts/validate_repository.py` passed; strict OpenSpec validation passed. Implementation files are `docs/agent-vps.md` and `openspec/changes/establish-agent-vps-baseline/`; pre-existing untracked `.opencode/skills/` harness files were left untouched |

A verification invocation without sudo initially returned `ERROR: You need to be root to run this script`; rerunning the UFW checks with `sudo ufw status verbose` passed. No Kubernetes, GitHub workflow, DNS, or application release command was executed during this phase.
