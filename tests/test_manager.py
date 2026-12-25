import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


manager = runpy.run_path(str(Path(__file__).resolve().parents[1] / "backend/manager.py"))
parse_config = manager["parse_config"]
import_file = manager["import_file"]
Problem = manager["Problem"]
KEY = "A" * 43 + "="
PROFILE = f"""[Interface]
PrivateKey = {KEY}
Address = 192.0.2.2/32
DNS = 192.0.2.1
Jc = 4
S3 = 20

[Peer]
PublicKey = {KEY}
AllowedIPs = 0.0.0.0/0, ::/0
""".encode()


class ProfileValidation(unittest.TestCase):
    def test_preserves_amnezia_parameters_and_detects_default_routes(self):
        self.assertEqual(parse_config(PROFILE), (PROFILE, {4, 6}))
        explicit_table = PROFILE.replace(b"Jc", b"Table = 100\nJc")
        self.assertEqual(parse_config(explicit_table), (explicit_table, set()))

    def test_accepts_crlf_comments_and_disabled_saveconfig(self):
        config = PROFILE.replace(b"Jc", b"# PostUp = true\nSaveConfig = false\nJc")
        self.assertEqual(parse_config(config.replace(b"\n", b"\r\n")), (config, {4, 6}))

    def test_rejects_quick_hooks_and_automatic_config_rewrites(self):
        for field in (b"PrEup", b"PostUp", b"PreDown", b"PostDown", b"SaveConfig"):
            with self.subTest(field=field), self.assertRaisesRegex(Problem, "^unsafe_config$"):
                parse_config(PROFILE.replace(b"Jc", b"\t" + field + b" = true\t\nJc"))

    def test_rejects_malformed_configurations(self):
        for config in (PROFILE.replace(b"Jc", b"J\0c"), PROFILE.replace(b"[Interface]", b"[Unknown]")):
            with self.subTest(config=config), self.assertRaisesRegex(Problem, "^invalid_config$"):
                parse_config(config)

    def test_rejects_dns_search_without_server(self):
        with self.assertRaisesRegex(Problem, "^dns_address$"):
            parse_config(PROFILE.replace(b"DNS = 192.0.2.1", b"DNS = example.test"))

    def test_source_is_a_bounded_regular_local_file(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            config = base / "profile with spaces.conf"
            config.write_bytes(PROFILE)
            self.assertEqual(import_file(config.as_uri()), PROFILE)
            link = base / "link.conf"
            link.symlink_to(config)
            fifo = base / "fifo.conf"
            os.mkfifo(fifo)
            large = base / "large.conf"
            with large.open("wb") as stream:
                stream.truncate(manager["MAX_SIZE"] + 1)
            for url in (link.as_uri(), fifo.as_uri(), large.as_uri(), "https://example.test/tunnel.conf"):
                with self.subTest(url=url), self.assertRaisesRegex(Problem, "^invalid_file$"):
                    import_file(url)

    def test_default_route_guard_covers_both_protocol_families(self):
        scope = manager["control"].__globals__
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            ipv4 = PROFILE.replace(b", ::/0", b"")
            ipv6 = PROFILE.replace(b"0.0.0.0/0, ", b"")
            with patch.dict(scope, {"PROFILES": base, "read_file": lambda path, **_: (
                ipv4 if path.stem == "ipv4" else ipv6
            )}):
                with self.assertRaisesRegex(Problem, "^route_conflict$"):
                    manager["control"]("start", "ipv4", base / "ipv4.conf", {"ipv6"}, "inactive")


if __name__ == "__main__":
    unittest.main()
