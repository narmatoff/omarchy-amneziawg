#!/usr/bin/python -I
from __future__ import annotations

import fcntl
import ipaddress
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

EXECUTABLE = "/usr/bin/omarchy-amneziawg"
PROFILES = Path("/etc/amnezia/amneziawg")
UNIT_PREFIX = "omarchy-amneziawg@"
MAX_SIZE = 1024 * 1024
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,14}")
KEY = re.compile(r"[A-Za-z0-9+/]{43}=")
DOMAIN = re.compile(r"~?(?:[A-Za-z0-9_][A-Za-z0-9_.-]{0,251}|\.)")
HOOKS = {"preup", "postup", "predown", "postdown"}
# Data options understood by awg and awg-quick. Review new directives before
# allowing them in a profile read by the system service.
DIRECTIVES = {
    "interface": frozenset({
        "privatekey", "listenport", "fwmark",
        "address", "dns", "mtu", "table", "saveconfig",
        "jc", "jmin", "jmax", "s1", "s2", "s3", "s4",
        "h1", "h2", "h3", "h4", "i1", "i2", "i3", "i4", "i5",
        "headerprotectionkey", "contentpaddingaddition",
        "rekeyaftertime", "rekeytimeout", "rejectaftertime", "keepalivetimeout",
        "maxhandshakeattempts", "randomtrailers", "disablecookies",
    }),
    "peer": frozenset({
        "publickey", "presharedkey", "endpoint", "allowedips",
        "persistentkeepalive", "advancedsecurity",
    }),
}
SYSTEMCTL = "/usr/bin/systemctl"
ENV = {"PATH": "/usr/bin", "LC_ALL": "C"}


class Problem(Exception):
    pass


def read_file(path, *, private=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SIZE:
            raise Problem("invalid_file")
        if private and (info.st_uid != 0 or info.st_mode & 0o077 or info.st_nlink != 1):
            raise Problem("storage")
        data = file.read(MAX_SIZE + 1)
        if not 0 < len(data) <= MAX_SIZE:
            raise Problem("invalid_file")
        return data


def import_file(url):
    try:
        location = urlsplit(url)
        path = Path(unquote(location.path, errors="strict"))
        if (location.scheme != "file" or location.netloc not in ("", "localhost")
                or location.query or location.fragment or not path.is_absolute()
                or path.suffix.lower() != ".conf"):
            raise Problem("invalid_file")
        return read_file(path)
    except (OSError, ValueError):
        raise Problem("invalid_file") from None


def parse_config(data):
    """Validate both configuration sections before saving or using a profile."""
    if not 0 < len(data) <= MAX_SIZE:
        raise Problem("invalid_file")
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeError:
        raise Problem("invalid_config") from None
    if re.search(r"[\x00-\x08\x0b-\x1f\x7f]", text):
        raise Problem("invalid_config")

    section = ""
    sections = []
    for line in text.split("\n"):
        line = line.partition("#")[0].strip(" \t")
        if not line:
            continue
        if line.lower() in ("[interface]", "[peer]"):
            section = line[1:-1].lower()
            sections.append((section, {}))
            continue
        field, equals, value = line.partition("=")
        field = field.strip(" \t")
        value = value.strip(" \t")
        if not section or not equals or not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", field):
            raise Problem("invalid_config")
        key = field.lower()
        if key in HOOKS or (key == "saveconfig" and value != "false"):
            raise Problem("unsafe_config")
        if key not in DIRECTIVES[section]:
            raise Problem("unsupported_directive")
        sections[-1][1].setdefault(key, []).append(value)

    if not sections or sections[0][0] != "interface" or any(
        section != "peer" for section, _ in sections[1:]
    ):
        raise Problem("invalid_config")

    interface = sections[0][1]
    private_keys = interface.get("privatekey", [])
    if len(private_keys) != 1 or not KEY.fullmatch(private_keys[0]):
        raise Problem("invalid_config")

    defaults = set()
    try:
        for addresses in interface.get("address", []):
            if not re.fullmatch(r"[0-9A-Fa-f:./, \t]+", addresses):
                raise ValueError
            for address in addresses.replace(",", " ").split():
                ipaddress.ip_interface(address)
        dns_ip = False
        for servers in interface.get("dns", []):
            for server in servers.replace(",", " ").split():
                try:
                    if not re.fullmatch(r"[0-9A-Fa-f:.]+(?:%[A-Za-z0-9_.-]+)?", server):
                        raise ValueError
                    ipaddress.ip_address(server)
                    dns_ip = True
                except ValueError:
                    if ":" in server or re.fullmatch(r"[0-9.]+", server) or not DOMAIN.fullmatch(server):
                        raise ValueError from None
        if "dns" in interface and not dns_ip:
            raise Problem("dns_address")
        for mtu in interface.get("mtu", []):
            if not re.fullmatch(r"[0-9]{1,5}", mtu) or not 0 < int(mtu) <= 65535:
                raise ValueError
        tables = interface.get("table", ["auto"])
        if len(tables) != 1 or not re.fullmatch(r"[0-9]{1,10}|[A-Za-z_][A-Za-z0-9_.-]*", tables[0]):
            raise ValueError
        for _, peer in sections[1:]:
            keys = peer.get("publickey", [])
            if len(keys) != 1 or not KEY.fullmatch(keys[0]):
                raise ValueError
            if any(not KEY.fullmatch(key) for key in peer.get("presharedkey", [])):
                raise ValueError
            for addresses in peer.get("allowedips", []):
                for address in addresses.replace(",", " ").split():
                    network = ipaddress.ip_network(address, strict=False)
                    if network.prefixlen == 0 and tables[0] == "auto":
                        defaults.add(network.version)
    except ValueError:
        raise Problem("invalid_config") from None
    return text.encode("utf-8"), defaults


def secure_storage():
    for path in (PROFILES.parent, PROFILES):
        try:
            info = path.lstat()
        except FileNotFoundError:
            raise Problem("storage") from None
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise Problem("storage")
    if info.st_mode & 0o077:
        raise Problem("storage")


def output(*command):
    result = subprocess.run(command, env=ENV, text=True, capture_output=True, timeout=5)
    if result.returncode:
        raise Problem("backend")
    return result.stdout


def service(name):
    return f"{UNIT_PREFIX}{name}.service"


def tunnel_states():
    active = set(output("/usr/bin/awg", "show", "interfaces").split())
    lines = output(
        SYSTEMCTL, "list-units", "--all", "--plain", "--no-legend", "--no-pager",
        f"{UNIT_PREFIX}*.service",
    )
    states = {}
    for line in lines.splitlines():
        unit, _, state, *_ = line.split(None, 4)
        states[unit.removeprefix(UNIT_PREFIX).removesuffix(".service")] = state
    return active, states


def report_status():
    active, states = tunnel_states()
    profiles = []
    for path in sorted(PROFILES.glob("*.conf"), key=lambda path: path.stem.casefold()):
        name = path.stem
        if not NAME.fullmatch(name):
            continue
        state = states.get(name, "inactive")
        if state == "active" and name not in active:
            state = "failed"
        if state not in {"active", "activating", "deactivating", "reloading"} and name in active:
            state = "external"
        profiles.append({"name": name, "status": state})
        if len(profiles) == 256:
            break
    print(json.dumps({"profiles": profiles}), flush=True)


def run_service(verb, name):
    result = subprocess.run(
        [SYSTEMCTL, "--no-ask-password", verb, service(name)],
        env=ENV, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, timeout=55,
    )
    if result.returncode:
        raise Problem("start_failed" if verb == "start" else "stop_failed")


def control(verb, name, path, active, state):
    if state in {"activating", "deactivating", "reloading"}:
        raise Problem("busy")
    if verb == "stop":
        if name in active and state != "active":
            raise Problem("external")
        if state == "active":
            parse_config(read_file(path, private=True))
            run_service("stop", name)
        return

    if name in active:
        if state == "active":
            return
        raise Problem("external")

    _, defaults = parse_config(read_file(path, private=True))
    if defaults:
        for other in active:
            if not NAME.fullmatch(other):
                raise Problem("route_conflict")
            try:
                _, existing = parse_config(read_file(PROFILES / f"{other}.conf", private=True))
            except (OSError, Problem):
                raise Problem("route_conflict") from None
            # awg-quick removes shared default-route rules in both address families.
            if existing:
                raise Problem("route_conflict")
    if state == "active":
        # systemd can retain a oneshot service after its interface disappeared.
        subprocess.run(
            [SYSTEMCTL, "--no-ask-password", "stop", service(name)], env=ENV,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=25,
        )
    run_service("start", name)
    if name not in output("/usr/bin/awg", "show", "interfaces").split():
        raise Problem("start_failed")


def edit(verb, path, online):
    if online:
        raise Problem("profile_active")
    if verb == "import" and os.path.lexists(path):
        raise Problem("exists")
    if verb != "import":
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1:
            raise Problem("storage")
    if verb == "remove":
        path.unlink()
        return

    data, _ = parse_config(sys.stdin.buffer.read(MAX_SIZE + 1))
    with tempfile.NamedTemporaryFile(mode="wb", dir=PROFILES, prefix=".omarchy-", delete=False) as file:
        draft = Path(file.name)
        try:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
            if verb == "replace":
                draft.replace(path)
            else:
                os.link(draft, path)
        finally:
            draft.unlink(missing_ok=True)


def as_root(channel, verb, name):
    secure_storage()
    if (channel, verb, name) == ("access", "status", ""):
        report_status()
        return
    if not NAME.fullmatch(name):
        raise Problem("invalid_name")
    path = PROFILES / f"{name}.conf"
    lock = PROFILES / ".omarchy.lock"
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    with os.fdopen(fd, "rb+") as guard:
        try:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Problem("busy") from None
        active, states = tunnel_states()
        state = states.get(name, "inactive")
        if channel == "access" and verb in {"start", "stop"}:
            control(verb, name, path, active, state)
        elif channel == "edit" and verb in {"import", "replace", "remove"}:
            edit(verb, path, name in active or state not in {"inactive", "failed"})
        else:
            raise Problem("invalid_request")


def request(args):
    if not 2 <= len(args) <= 4:
        raise Problem("invalid_request")
    channel, verb = args[:2]
    name = args[2] if len(args) >= 3 else ""
    source = args[3] if len(args) == 4 else ""
    expects_file = channel == "edit" and verb in {"import", "replace"}
    if expects_file != bool(source) and os.geteuid() != 0:
        raise Problem("invalid_request")
    if os.geteuid() == 0:
        as_root(channel, verb, name)
        return 0

    data = import_file(source) if expects_file else b""
    if expects_file:
        data, _ = parse_config(data)
    result = subprocess.run(
        ["/usr/bin/pkexec", "--disable-internal-agent", EXECUTABLE, *args[:3]],
        input=data, stderr=subprocess.DEVNULL,
    )
    if result.returncode in (126, 127):
        raise Problem("auth")
    return result.returncode


def main():
    try:
        return request(sys.argv[1:])
    except Problem as error:
        code = str(error)
    except FileNotFoundError:
        code = "missing"
    except FileExistsError:
        code = "exists"
    except (OSError, subprocess.SubprocessError):
        code = "backend"
    print(json.dumps({"error": code}), flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
