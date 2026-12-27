# AmneziaWG for Omarchy

Manage AmneziaWG tunnels from the Omarchy bar. The shield shows whether a tunnel interface is up and opens a themed panel for connecting, importing, replacing, and deleting profiles. The panel uses the current Omarchy theme and includes English and Russian translations.

![AmneziaWG panel with two sample profiles](preview.png)

## Requirements

- Omarchy 4.6 or newer, with the Omarchy shell and its PolicyKit agent.
- `amneziawg-tools` and either an AmneziaWG kernel module or `amneziawg-go`. Install these through your Arch package sources.
- Python, systemd, PolicyKit, and iproute2 for the backend. Building its package uses Arch's `base-devel` tools.
- A working `resolvconf` implementation for profiles that set DNS. Omarchy can use `systemd-resolvconf` with systemd-resolved. Default-route profiles need nftables or iptables as supported by `awg-quick`.

## Install

Install the widget and the backend separately. The widget runs in the Omarchy shell. The backend is a local Arch package that installs the helper, PolicyKit actions, and the systemd tunnel unit.

Copy the full reviewed commit SHA from the marketplace listing and insert it below. The build starts only after Git has checked out that commit in detached mode and verified `HEAD` against the supplied SHA.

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

Prepare the profile directory and grant your local desktop user access to the tunnel controls:

```sh
sudo install -d -m 0700 -o root -g root /etc/amnezia/amneziawg
sudo gpasswd --add "$(id -un)" omarchy-amneziawg
```

Sign out and back in to apply group membership. Add the widget:

```sh
omarchy plugin add https://github.com/narmatoff/omarchy-amneziawg.git --enable
```

The widget can be positioned alongside the network icon with:

```sh
omarchy bar move narmatoff.amneziawg --after omarchy.network
```

## Use

Click the shield or run `omarchy-shell shell summon narmatoff.amneziawg`. Choose a profile and press **Connect** or **Disconnect**. Use **Import** to open a local AmneziaWG `.conf` file. Imported interface names are limited to 15 characters. An existing profile can be replaced or deleted while its tunnel is down.

The panel also recognizes existing profiles in `/etc/amnezia/amneziawg/`. Files should be owned by root, readable only by root, and named after their interface. Stop a tunnel in the tool that started it before managing it from this panel. Only one AmneziaWG tunnel should manage a default route at a time. Split-tunnel profiles can run alongside it.

**Tunnel up** means the local interface is up. Check your connection separately if you need to verify that a remote peer is reachable.

## Permissions and profile storage

- The `omarchy-amneziawg` group grants an active local session permission to list profile names and start or stop the plugin's tunnels. Add only users you trust to change the machine's network routes.
- Import, replacement, and deletion require administrator authentication through PolicyKit. The file picker opens the source file with the desktop user's permissions and sends its contents to the helper through standard input.
- The backend stores imports as root-only files and uses `awg-quick` via its own systemd unit. It checks a section-specific list of supported fields on import, replacement, connection, and disconnection. Shell hooks, automatic config rewrites, and unknown fields are rejected. The unit suppresses raw parser output because it can include configuration values.
- Installation and upgrades of the widget use Omarchy's plugin manager. Installation of the backend and changes to profile directories or group membership are separate, explicit commands.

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
