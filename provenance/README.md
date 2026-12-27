# Reproduce the AmneziaWG 1.1.1 backend package

| Item | Value |
| --- | --- |
| Reviewed backend source | [`0ad902c2c4b880f4a9d03bc90a4137ff7cc40095`](https://github.com/narmatoff/omarchy-amneziawg/commit/0ad902c2c4b880f4a9d03bc90a4137ff7cc40095) |
| Marketplace candidate | [`da83f986124b881f77b1509e644bf7b52c947846`](https://github.com/narmatoff/omarchy-amneziawg/commit/da83f986124b881f77b1509e644bf7b52c947846) |
| Archive | `omarchy-amneziawg-backend-1.1.1-1-any.pkg.tar.xz` |
| Archive SHA-256 | `364e2b581a14900a9cdd4868be1a8fdfccf6837601e06464e3d80e36e69458e4` |
| Reviewed PKGBUILD SHA-256 | `fcd14aceb758214d4fd32a26f54a5a0341135e456213b231c46e7e86a7c398cf` |
| Build timestamp | `1798382130` |

Run the following on Linux with Git, Bash, GNU coreutils, `bsdtar`, `gzip` and `xz` with threaded compression support.

```sh
git clone --branch provenance/backend-v1.1.1 https://github.com/narmatoff/omarchy-amneziawg.git amneziawg-provenance
cd amneziawg-provenance
output=$(mktemp -d)
bash provenance/rebuild-backend-v1.1.1.sh "$output"
```

The rebuild exports the reviewed Git tree and runs its `package()` function in a fresh staging directory. It checks that `backend/` and `LICENSE` match the marketplace candidate. It generates the package payload and `.PKGINFO` from the reviewed source and the recorded build parameters. The original `.BUILDINFO` supplies the historical build environment inventory, and its PKGBUILD digest is checked against the exported recipe. The script regenerates `.MTREE` and the compressed archive, checks the SHA-256 above, and compares the whole output byte for byte with the bundled archive. It runs as the current user in a temporary directory and writes the rebuilt archive to the chosen output directory.

A separate check ran `makepkg` 7.1.0 with `SOURCE_DATE_EPOCH=1798382130` from the reviewed Git archive in a network-isolated sandbox. Replaying the original installed-package inventory as metadata reproduced the same 15,644 bytes. The package bundled in the candidate and the package on the release have the same SHA-256. [Backend release](https://github.com/narmatoff/omarchy-amneziawg/releases/tag/backend-v1.1.1)
