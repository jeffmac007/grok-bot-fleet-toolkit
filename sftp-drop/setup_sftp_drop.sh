#!/bin/bash
# Hardened one-way SFTP drop on a fresh Ubuntu/Debian server.
#
# A supplier (or any outside partner) pushes files into one chrooted folder. They get:
#   - SFTP only (ForceCommand internal-sftp), no shell, no port forwarding
#   - a chroot they cannot leave, with a single writable "incoming" folder
# Everyone else, including root, gets key-only SSH. UFW allows only port 22, fail2ban
# watches sshd, and unattended-upgrades keeps the OS patched.
#
# Run as root on the server:
#   DROP_USER=partner bash setup_sftp_drop.sh < password_file      # password on stdin
#   DROP_USER=partner DROP_PUBKEY_FILE=partner.pub ./setup_sftp_drop.sh   # key only
#
# The password is read from stdin (never an argument, never echoed, never stored).
# Prefer a public key: with DROP_PUBKEY_FILE set, password login stays disabled.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

DROP_USER="${DROP_USER:-partner}"
DROP_ROOT="/srv/sftp/${DROP_USER}"
PUBKEY_FILE="${DROP_PUBKEY_FILE:-}"

if [ "$(id -u)" -ne 0 ]; then echo "run as root" >&2; exit 1; fi

apt-get update -qq
apt-get install -y -qq unattended-upgrades fail2ban ufw openssh-server

cat > /etc/apt/apt.conf.d/20auto-upgrades <<'CONF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
CONF

getent group "$DROP_USER" >/dev/null || groupadd --system "$DROP_USER"
id -u "$DROP_USER" >/dev/null 2>&1 || \
  useradd --system --gid "$DROP_USER" --home-dir /incoming --shell /usr/sbin/nologin "$DROP_USER"

# chroot root must be owned by root and not writable by anyone else
mkdir -p "${DROP_ROOT}/incoming"
chown root:root /srv/sftp "$DROP_ROOT"
chmod 755 /srv/sftp "$DROP_ROOT"
chown "${DROP_USER}:${DROP_USER}" "${DROP_ROOT}/incoming"
chmod 755 "${DROP_ROOT}/incoming"

if [ -n "$PUBKEY_FILE" ]; then
  AUTH_PASSWORD=no
  install -d -m 755 -o root -g root "${DROP_ROOT}/.ssh"
  install -m 644 -o root -g root "$PUBKEY_FILE" "${DROP_ROOT}/.ssh/authorized_keys"
  AUTH_KEYS_LINE="    AuthorizedKeysFile ${DROP_ROOT}/.ssh/authorized_keys"
else
  AUTH_PASSWORD=yes
  AUTH_KEYS_LINE=""
  read -r DROP_PASS
  [ -n "$DROP_PASS" ] || { echo "empty password on stdin" >&2; exit 1; }
  echo "${DROP_USER}:${DROP_PASS}" | chpasswd
  DROP_PASS=""
  unset DROP_PASS
fi

cat > /etc/ssh/sshd_config.d/99-sftp-drop.conf <<CONF
# Global: key-only, no forwarding
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin prohibit-password
PubkeyAuthentication yes
X11Forwarding no
AllowTcpForwarding no
PermitTunnel no

# The drop account: SFTP only, chrooted
Match User ${DROP_USER}
    ChrootDirectory ${DROP_ROOT}
    ForceCommand internal-sftp
    PasswordAuthentication ${AUTH_PASSWORD}
${AUTH_KEYS_LINE}
    AllowTcpForwarding no
    X11Forwarding no
    PermitTunnel no
    AllowAgentForwarding no
CONF

# Some cloud images force PasswordAuthentication yes in their own drop-ins
for f in /etc/ssh/sshd_config.d/50-cloud-init.conf /etc/ssh/sshd_config.d/60-cloudimg-settings.conf; do
  [ -f "$f" ] && sed -i 's/^PasswordAuthentication/#PasswordAuthentication/' "$f" || true
done
grep -qE '^\s*Subsystem\s+sftp\s+' /etc/ssh/sshd_config || \
  echo 'Subsystem sftp internal-sftp' >> /etc/ssh/sshd_config

sshd -t
systemctl reload ssh || systemctl reload sshd

ufw --force reset >/dev/null
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw --force enable

systemctl enable --now fail2ban >/dev/null

echo "SETUP_OK for user ${DROP_USER}. Effective settings:"
sshd -T -C "user=${DROP_USER},host=localhost,addr=127.0.0.1" 2>/dev/null \
  | grep -E '^(passwordauthentication|forcecommand|chrootdirectory|allowtcpforwarding) ' || true
