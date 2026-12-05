# Hardened SFTP drop server

`setup_sftp_drop.sh` turns a fresh Ubuntu or Debian box into a one-folder drop for an outside
partner, such as a supplier pushing product feeds.

What it sets up:

- A no-shell system user locked to `ForceCommand internal-sftp`
- A chroot at `/srv/sftp/<user>` (root-owned) with one writable `incoming/` folder
- Key-only SSH for everyone else, no TCP forwarding, no tunnels, no X11
- UFW with only port 22 open, fail2ban on sshd, unattended security upgrades
- `sshd -t` before every reload, so a bad config never locks you out

Preferred use is a public key from the partner (`DROP_PUBKEY_FILE`). Password mode reads the
password from stdin so it never shows up in a process list or shell history. After setup,
check the effective settings the script prints and test a login from a second terminal before
closing your admin session.

An agent that watches the drop should only read `incoming/`, never write to it, and should
report counts and file names, not file contents.
