import os
import runpy
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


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

    def test_accepts_current_amnezia_fields_in_their_own_sections(self):
        config = PROFILE.replace(
            b"S3 = 20",
            b"s3 = 20\nI1 = <b 0x0102>\nRandomTrailers = off\nContentPaddingAddition = 4",
        ).replace(b"AllowedIPs", b"AdvancedSecurity = on\nEndpoint = vpn.example:51820\nAllowedIPs")
        self.assertEqual(parse_config(config), (config, {4, 6}))

    def test_rejects_unknown_fields_and_fields_in_the_wrong_section(self):
        for old, new in (
            (b"Jc", b"FutureInterfaceOption"),
            (b"AllowedIPs", b"FuturePeerOption"),
            (b"Jc", b"Endpoint"),
            (b"AllowedIPs", b"Table"),
        ):
            with self.subTest(field=new), self.assertRaisesRegex(Problem, "^unsupported_directive$"):
                parse_config(PROFILE.replace(old, new))

    def test_invalid_import_is_rejected_before_saving(self):
        scope = manager["edit"].__globals__
        config = PROFILE.replace(b"AllowedIPs", b"FuturePeerOption")
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "incoming.conf"
            stdin = SimpleNamespace(buffer=BytesIO(config))
            with patch.dict(scope, {"PROFILES": target.parent, "sys": SimpleNamespace(stdin=stdin)}):
                with self.assertRaisesRegex(Problem, "^unsupported_directive$"):
                    manager["edit"]("import", target, False)
            self.assertEqual(list(target.parent.iterdir()), [])

    def test_existing_profile_is_validated_before_systemd_is_called(self):
        scope = manager["control"].__globals__
        config = PROFILE.replace(b"Jc", b"FutureInterfaceOption")
        service_call = Mock()
        profile = Path("/etc/amnezia/amneziawg/demo.conf")
        with patch.dict(scope, {"read_file": lambda *args, **kwargs: config, "run_service": service_call}):
            with self.assertRaisesRegex(Problem, "^unsupported_directive$"):
                manager["control"]("start", "demo", profile, set(), "inactive")
            with self.assertRaisesRegex(Problem, "^unsupported_directive$"):
                manager["control"]("stop", "demo", profile, {"demo"}, "active")
        service_call.assert_not_called()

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
