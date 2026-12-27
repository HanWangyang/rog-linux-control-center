"""Run standalone regression scripts with a private desktop per script."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ("timeout", "xvfb-run", "Xvfb", "xauth", "dbus-run-session", "node")


def run(script):
    # A short path also leaves room for nested D-Bus and Unix socket names.
    with tempfile.TemporaryDirectory(prefix="rog-", dir="/tmp") as tmp:
        env = dict(
            PATH=os.environ["PATH"], LC_ALL="C.UTF-8", HOME=tmp, TMPDIR=tmp,
            XDG_CONFIG_HOME=f"{tmp}/config", XDG_CACHE_HOME=f"{tmp}/cache",
            XDG_DATA_HOME=f"{tmp}/data", XDG_STATE_HOME=f"{tmp}/state",
            XDG_RUNTIME_DIR=tmp, DBUS_SYSTEM_BUS_ADDRESS=f"unix:path={tmp}/no-system-bus",
            GDK_BACKEND="x11", GTK_A11Y="none", GSK_RENDERER="cairo",
            NO_AT_BRIDGE="1", GIO_USE_VFS="local", GSETTINGS_BACKEND="memory",
            WEBKIT_DISABLE_DMABUF_RENDERER="1", LIBGL_ALWAYS_SOFTWARE="1",
        )
        command = [
            "timeout", "-k", "5s", "130s",
            "xvfb-run", "-a", "-e", "/dev/stderr", "-s", "-screen 0 1750x1240x24 -nolisten tcp",
            "dbus-run-session", "--", "/usr/bin/python3", "-I", "-B", str(script),
        ]
        result = subprocess.run(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return result.returncode, result.stdout.decode(errors="replace")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tests", nargs="*", help="test names, e.g. power_login ring (default: all)")
    parser.add_argument("-j", "--jobs", type=int, default=1, help="parallel scripts (default: 1)")
    parser.add_argument("--list", action="store_true", help="list tests without running them")
    args = parser.parse_args()
    available = {p.stem: p for p in sorted((ROOT / "tests").glob("*.py")) if p.is_file()}
    if not available:
        parser.error("No tests found in tests/")
    names = args.tests or list(available)
    unknown = set(names) - available.keys()
    if unknown:
        parser.error("Unknown tests: " + ", ".join(sorted(unknown)))
    if args.list:
        print(*names, sep="\n")
        return 0
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if os.geteuid() == 0 or os.getuid() != os.geteuid():
        parser.error("Run as a regular user")
    missing = [name for name in REQUIRED if not shutil.which(name)]
    if missing:
        parser.error("Missing tools in PATH: " + ", ".join(missing) + " (see CONTRIBUTING.md)")

    failed = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = pool.map(run, (available[name] for name in names))
        for name, (code, output) in zip(names, results):
            if code:
                failed.append(name)
                print(f"FAIL {name} (exit {code})\n{output}", flush=True)
            else:
                print(f"PASS {name}", flush=True)
    print(f"{len(names) - len(failed)}/{len(names)} passed", flush=True)
    if failed:
        print("Failed:", *failed, file=sys.stderr)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main())
