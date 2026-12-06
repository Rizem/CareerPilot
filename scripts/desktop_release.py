"""Local, validated desktop release manager. No remote downloads or database writes."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
VERSION_RE = re.compile(r"\d+\.\d+\.\d+(?:\.\d+)?")
HASH_RE = re.compile(r"[0-9a-f]{64}")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def source_files(root: Path) -> list[Path]:
    files: set[Path] = set()
    for folder, extensions in (
        ("desktop", {".cs", ".xaml", ".csproj", ".ico", ".png", ".svg", ".resx"}),
        ("backend/app", {".py"}),
        ("backend/migrations", {".py", ".mako"}),
        ("frontend/src", {".ts", ".tsx", ".js", ".css", ".json", ".svg"}),
        ("frontend/offline", {".js", ".css", ".html", ".json"}),
    ):
        for p in (root / folder).rglob("*"):
            if p.is_file() and p.suffix.lower() in extensions and not {"bin", "obj", "__pycache__", "node_modules"} & set(p.relative_to(root / folder).parts):
                files.add(p)
    for name in ("backend/pyproject.toml", "backend/uv.lock", "backend/alembic.ini",
                 "frontend/package.json", "frontend/package-lock.json", "frontend/index.html", "frontend/vite.config.ts"):
        p = root / name
        if p.is_file():
            files.add(p)
    return sorted(files, key=lambda p: p.relative_to(root).as_posix())


def fingerprint(root: Path) -> str:
    h = hashlib.sha256()
    for p in source_files(root):
        h.update(p.relative_to(root).as_posix().encode("utf-8"))
        h.update(b"\0")
        h.update(bytes.fromhex(digest(p)))
    return h.hexdigest()


def current_version(root: Path) -> str:
    value = ET.parse(root / "desktop/CareerPilot.Desktop.csproj").findtext(".//Version") or ""
    if not VERSION_RE.fullmatch(value):
        raise ValueError("Invalid project version.")
    return value


def read_state(root: Path) -> dict:
    try:
        data = json.loads((root / "release/current.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def validated_exe(root: Path, entry: object) -> Path | None:
    if not isinstance(entry, dict):
        return None
    name, sha = entry.get("path"), entry.get("sha256")
    if not isinstance(name, str) or not isinstance(sha, str) or not HASH_RE.fullmatch(sha):
        return None
    try:
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts or len(relative.parts) < 3 or relative.parts[0] != "release":
            return None
        exe = (root / relative).resolve()
        release = (root / "release").resolve()
        if not exe.is_relative_to(release) or exe.name != "CareerPilot.exe" or not exe.is_file():
            return None
        return exe if digest(exe) == sha else None
    except (OSError, ValueError):
        return None


def write_state(root: Path, state: dict) -> None:
    target = root / "release/current.json"
    temp = target.with_name("current." + uuid.uuid4().hex + ".tmp")
    try:
        temp.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(temp, target)
    finally:
        if temp.exists():
            temp.unlink()


@contextmanager
def release_lock(root: Path):
    # OS-managed lock releases on a crash; the small lock file can remain.
    import msvcrt
    (root / "release").mkdir(exist_ok=True)
    with (root / "release/update.lock").open("a+b") as lock:
        if lock.tell() == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError("Another CareerPilot update is already running.") from exc
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def check_exe(exe: Path) -> None:
    subprocess.run([str(exe), "--self-test"], cwd=exe.parent, check=True, timeout=90,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def sync_alias(root: Path, exe: Path) -> bool:
    """Keep legacy direct EXE location current; never stop a running application."""
    alias = root / "release/CareerPilot.exe"
    tmp = alias.with_name("CareerPilot." + uuid.uuid4().hex + ".tmp")
    try:
        wanted = digest(exe)
        if alias.is_file():
            prior = digest(alias)
            if prior == wanted:
                return True
            # Preserve an older direct EXE if not already present as a numbered build.
            old = root / "release" / ("archive-" + prior[:12]) / "CareerPilot.exe"
            if not old.exists():
                old.parent.mkdir(exist_ok=True)
                shutil.copy2(alias, old)
        shutil.copy2(exe, tmp)
        if digest(tmp) != wanted:
            raise OSError("Alias checksum mismatch.")
        os.replace(tmp, alias)
        return True
    except OSError as exc:
        print(f"Direct EXE alias could not be replaced ({exc}). The stable launcher is still current.", file=sys.stderr)
        return False
    finally:
        if tmp.exists():
            tmp.unlink()


def activate(root: Path, exe: Path, version: str, source: str, prior: dict) -> Path:
    entry = {"version": version, "path": exe.relative_to(root).as_posix(),
             "sha256": digest(exe), "source": source}
    previous = prior.get("active") if validated_exe(root, prior.get("active")) else prior.get("previous")
    if previous == entry or (isinstance(previous, dict) and previous.get("source") == source):
        previous = prior.get("previous")
    write_state(root, {"active": entry, "previous": previous, "pinned": False})
    sync_alias(root, exe)
    print(f"Active release: {version} | {exe}")
    return exe


def publish(root: Path, *, force: bool = False) -> Path:
    with release_lock(root):
        state = read_state(root)
        before = fingerprint(root)
        active = validated_exe(root, state.get("active"))
        version = current_version(root)
        if active and state["active"].get("source") == before and not force and not state.get("pinned"):
            sync_alias(root, active)
            print(f"Already current: {state['active']['version']}")
            return active
        dotnet = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "dotnet/dotnet.exe"
        if not dotnet.is_file():
            raise RuntimeError(".NET SDK is missing. Previous release remains active.")
        # Test backend against temporary fixtures before switching any executable.
        python = root / "backend/.venv/Scripts/python.exe"
        # Starlette TestClient needs an asyncio wakeup socket. Fail early if the
        # current environment prohibits it; never skip the required HTTP tests.
        try:
            subprocess.run([str(python), "-c", "import socket; a,b=socket.socketpair(); a.close(); b.close()"], cwd=root / "backend", check=True, timeout=8)
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
            raise RuntimeError("Local sockets are restricted in this execution environment. Run the standard updater in the normal Windows session; previous release remains active.") from exc
        subprocess.run([str(python), "-m", "pytest", "-q"], cwd=root / "backend", check=True, timeout=180)
        # A new immutable directory avoids overwrite locks and partial activation.
        folder = root / "release" / f"{version}-{before[:10]}-{uuid.uuid4().hex[:6]}"
        env = os.environ.copy()
        env.update(DOTNET_CLI_HOME=str(root / ".cache/dotnet"), DOTNET_CLI_TELEMETRY_OPTOUT="1",
                   DOTNET_GENERATE_ASPNET_CERTIFICATE="false")
        subprocess.run([str(dotnet), "publish", "CareerPilot.Desktop.csproj", "-c", "Release", "-r", "win-x64",
                        "--self-contained", "false", "-p:PublishSingleFile=true", "-p:DebugType=None",
                        "-p:DebugSymbols=false", "--ignore-failed-sources", "-o", str(folder), "-v", "minimal"],
                       cwd=root / "desktop", env=env, check=True, timeout=300)
        exe = folder / "CareerPilot.exe"
        check_exe(exe)
        if fingerprint(root) != before:
            raise RuntimeError("Sources changed during build. Previous release stays active; run update again.")
        return activate(root, exe, version, before, state)


def adopt(root: Path) -> Path:
    """Bootstrap the already built numbered release after a successful self-test."""
    with release_lock(root):
        version = current_version(root)
        exe = root / "release" / version / "CareerPilot.exe"
        if not exe.is_file():
            raise RuntimeError("Numbered release missing.")
        source = fingerprint(root)
        check_exe(exe)
        if fingerprint(root) != source:
            raise RuntimeError("Sources changed during self-test.")
        prior = read_state(root)
        if not prior:
            # Seed the predecessor from the previous numbered release, never from
            # an unverified arbitrary path.
            def version_tuple(s: str) -> tuple[int, ...]:
                return tuple(int(x) for x in s.split("."))
            candidates = sorted(
                (p for p in (root / "release").iterdir() if p.is_dir()
                 and VERSION_RE.fullmatch(p.name) and version_tuple(p.name) < version_tuple(version)),
                key=lambda p: version_tuple(p.name), reverse=True)
            for folder in candidates:
                previous = folder / "CareerPilot.exe"
                if not previous.is_file():
                    continue
                try:
                    check_exe(previous)
                    prior["active"] = {"version": folder.name, "path": previous.relative_to(root).as_posix(),
                                       "sha256": digest(previous), "source": None}
                    break
                except (OSError, subprocess.SubprocessError):
                    continue
        return activate(root, exe, version, source, prior)


def rollback(root: Path) -> Path:
    with release_lock(root):
        state = read_state(root)
        previous = validated_exe(root, state.get("previous"))
        if previous is None:
            raise RuntimeError("No verified previous desktop release is available.")
        check_exe(previous)
        write_state(root, {"active": state["previous"], "previous": state.get("active"), "pinned": True})
        sync_alias(root, previous)
        print("Previous desktop release selected. Run Update_CareerPilot.cmd to resume updates.")
        return previous


def launch(root: Path) -> None:
    state = read_state(root)
    active = validated_exe(root, state.get("active"))
    try:
        if active is None or (not state.get("pinned") and state["active"].get("source") != fingerprint(root)):
            print("Source changes detected; preparing the next verified release.")
            active = publish(root)
        else:
            sync_alias(root, active)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Update failed: {exc}", file=sys.stderr)
        if active is None:
            raise
        print("Launching the previous verified desktop EXE.", file=sys.stderr)
    assert active is not None
    subprocess.Popen([str(active)], cwd=root)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("publish", "launch", "adopt", "rollback", "status"))
    parser.add_argument("--force", action="store_true", help="Rebuild even if source fingerprint is unchanged.")
    args = parser.parse_args()
    try:
        if args.command == "publish":
            publish(ROOT, force=args.force)
        elif args.command == "launch":
            launch(ROOT)
        elif args.command == "adopt":
            adopt(ROOT)
        elif args.command == "rollback":
            rollback(ROOT)
        else:
            state = read_state(ROOT)
            print(json.dumps(state, indent=2, ensure_ascii=False))
            return 0 if validated_exe(ROOT, state.get("active")) else 1
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"CareerPilot: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
