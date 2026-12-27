# AmneziaWG for Omarchy

Manage AmneziaWG tunnels from the Omarchy bar. The shield shows whether a tunnel interface is up and opens a themed panel for connecting, importing, replacing, and deleting profiles. The panel uses the current Omarchy theme and includes English and Russian translations.

![AmneziaWG panel with two sample profiles](preview.png)

## Requirements

- Omarchy 4.6 or newer, with the Omarchy shell and its PolicyKit agent.
- `amneziawg-tools` and either an AmneziaWG kernel module or `amneziawg-go`. The setup action installs missing packages through Omarchy.
- Python, systemd, PolicyKit, and iproute2 for the system component. The packaged backend is architecture-independent.
- A working `resolvconf` implementation for profiles that set DNS. Omarchy can use `systemd-resolvconf` with systemd-resolved. Default-route profiles need nftables or iptables as supported by `awg-quick`.

## Install

Use Omarchy's plugin manager to add and enable the widget.

```sh
omarchy plugin add https://github.com/narmatoff/omarchy-amneziawg.git --enable
```

Click the shield in the bar and choose **Set up AmneziaWG**. Confirm the administrator prompt in the Omarchy terminal. Setup installs missing dependencies, verifies the bundled backend package against a pinned SHA-256, and prepares access for your desktop user. Reopen the shield to import a profile. If the terminal asks you to sign out, sign out and back in to activate group membership.

This repository includes the [backend package](https://github.com/narmatoff/omarchy-amneziawg/releases/tag/backend-v1.1.1) built from the [reviewed 1.1.1 commit](https://github.com/narmatoff/omarchy-amneziawg/commit/0ad902c2c4b880f4a9d03bc90a4137ff7cc40095). It installs the system helper, PolicyKit actions and systemd tunnel unit.

After initial setup, the gear in the panel opens the same action for repair or backend upgrades. If an upgrade is needed, disconnect the AmneziaWG tunnels first.

Place the widget alongside the network icon with Omarchy's bar manager.

```sh
omarchy bar move narmatoff.amneziawg --after omarchy.network
```

### Build the backend from source

If you prefer to build the backend, install Arch's `base-devel` and the AmneziaWG dependencies first. Copy the full reviewed commit SHA from the marketplace listing and insert it below. The build starts only after Git has checked out that commit in detached mode and verified `HEAD` against the supplied SHA.

```bash
reviewed_commit='PASTE_THE_FULL_REVIEWED_COMMIT_SHA_HERE'
(
  set -eu
  if ! [[ $reviewed_commit =~ ^[0-9a-f]{40}$ ]]; then
    printf '%s\n' 'Enter the full reviewed commit SHA from the marketplace listing.' >&2
    exit 1
  fi
  git clone --no-checkout https://github.com/narmatoff/omarchy-amneziawg.git omarchy-amneziawg
  cd omarchy-amneziawg
  git checkout --detach "$reviewed_commit"
  test "$(git rev-parse HEAD)" = "$reviewed_commit"
  omarchy plugin validate .
  cd backend
  makepkg --syncdeps --install
)
```

If you built the backend yourself, prepare storage and grant access with **Set up AmneziaWG** in the widget or these commands.

```sh
sudo install -d -m 0700 -o root -g root /etc/amnezia/amneziawg
sudo gpasswd --add "$(id -un)" omarchy-amneziawg
```

Sign out and back in to apply group membership.

## Use

Click the shield or run `omarchy-shell shell summon narmatoff.amneziawg`. Choose a profile and press **Connect** or **Disconnect**. Use **Import** to open a local AmneziaWG `.conf` file. Imported interface names are limited to 15 characters. An existing profile can be replaced or deleted while its tunnel is down.

The panel also recognizes existing profiles in `/etc/amnezia/amneziawg/`. Files should be owned by root, readable only by root, and named after their interface. Stop a tunnel in the tool that started it before managing it from this panel. Only one AmneziaWG tunnel should manage a default route at a time. Split-tunnel profiles can run alongside it.

**Tunnel up** means the local interface is up. Check your connection separately if you need to verify that a remote peer is reachable.

## Permissions and profile storage

- The `omarchy-amneziawg` group grants an active local session permission to list profile names and start or stop the plugin's tunnels. Add only users you trust to change the machine's network routes.
- Import, replacement, and deletion require administrator authentication through PolicyKit. The file picker opens the source file with the desktop user's permissions and sends its contents to the helper through standard input.
- The backend stores imports as root-only files and uses `awg-quick` via its own systemd unit. It checks a section-specific list of supported fields on import, replacement, connection, and disconnection. Shell hooks, automatic config rewrites, and unknown fields are rejected. The unit suppresses raw parser output because it can include configuration values.
- The Omarchy plugin manager handles widget installation and upgrades. The setup action starts only when clicked and requests administrator approval in the terminal for backend installation and group access.

Supported fields are case-insensitive.

- `[Interface]` accepts `PrivateKey`, `ListenPort`, `FwMark`, `Address`, `DNS`, `MTU`, `Table`, `SaveConfig=false`, `Jc`, `Jmin`, `Jmax`, `S1`–`S4`, `H1`–`H4`, `I1`–`I5`, `HeaderProtectionKey`, `ContentPaddingAddition`, `RekeyAfterTime`, `RekeyTimeout`, `RejectAfterTime`, `KeepaliveTimeout`, `MaxHandshakeAttempts`, `RandomTrailers`, and `DisableCookies`.
- `[Peer]` accepts `PublicKey`, `PresharedKey`, `Endpoint`, `AllowedIPs`, `PersistentKeepalive`, and `AdvancedSecurity`.

## Remove

Disconnect tunnels opened from the panel before removing the backend. Remove the widget and the package:

```sh
omarchy plugin remove narmatoff.amneziawg
sudo pacman -R omarchy-amneziawg-backend
```

Profiles are retained in `/etc/amnezia/amneziawg/`. To remove the access group created for the plugin, run `sudo groupdel omarchy-amneziawg`. Sign out and back in to refresh group membership.

## Local checks

```sh
omarchy plugin validate .
python -m unittest discover -s tests
```
