"""Read JavaScript pages with Obscura, a small headless browser that needs no Chromium.

Obscura (https://github.com/h4ckf0r0day/obscura, Apache-2.0) is one executable.
AgentWeb starts it once per page without cookies, credentials, or API keys, and
under AgentWeb's own user agent. Its stealth mode is never used. Install it with
``python -m agentweb.obscura install``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

from .errors import BrowserActionError, BrowserTimeoutError
from .fetch import USER_AGENT

VERSION = "0.2.9"
_RELEASES = "https://github.com/h4ckf0r0day/obscura/releases/download"
# Standard builds without screenshots and without stealth, with the checksums of the release.
_BUILDS = {
    ("linux", "x86_64"): ("obscura-x86_64-linux-no-render.tar.gz", "49e252e1d030f367fd1c8cbf62a456b70cbacf4be5e848cb96f39eaec3b5aad5"),
    ("linux", "aarch64"): ("obscura-aarch64-linux-no-render.tar.gz", "2e3257b1d6c73c5dd39d37bc5565442cb806140427b35042d479da9d8b1235d0"),
    ("darwin", "x86_64"): ("obscura-x86_64-macos-no-render.tar.gz", "5bd8b067e2fabd0989496b91c543f74a1ec00e44499e29018553b0152a69ec11"),
    ("darwin", "aarch64"): ("obscura-aarch64-macos-no-render.tar.gz", "b3de912fbe7a890cf1e148d19f3e97133a6fe2f2df7f54e9619d9a92f482777f"),
    ("windows", "x86_64"): ("obscura-x86_64-windows-no-render.zip", "34fe04b5fea0687a456cfb31b392a6880e1e8931c64dcd688156df14bdcd99bb"),
}
_FILES = {"obscura", "obscura.exe", "vcruntime140.dll", "vcruntime140_1.dll"}
_EXECUTABLE = "obscura.exe" if os.name == "nt" else "obscura"
_MAX_HTML = 4_000_000
_THIN_TEXT = 200
_runtime_executable: str | None = None  # installed by this process
_install_problem: str | None = None
_PAGE_SCRIPT = (
    "(()=>{let size=0;if(document.body){const copy=document.body.cloneNode(true);"
    "copy.querySelectorAll('script,style,noscript,template,nav,footer').forEach(node=>node.remove());"
    "size=copy.textContent.replace(/\\s+/g,' ').trim().length}"
    "return JSON.stringify({url:location.href,title:document.title,size,"
    f"html:document.documentElement.outerHTML.slice(0,{_MAX_HTML})}})}})()"
)


def install_directory() -> Path:
    return Path(sys.prefix) / "obscura"


def find_obscura() -> str | None:
    """Return the executable to use, or None when it is missing or turned off."""
    if os.getenv("AGENTWEB_OBSCURA", "1") == "0":
        return None
    configured = os.getenv("AGENTWEB_OBSCURA_PATH")
    if configured:
        return configured if os.path.isfile(configured) else None
    if _runtime_executable and os.path.isfile(_runtime_executable):
        return _runtime_executable
    installed = install_directory() / _EXECUTABLE
    return str(installed) if installed.is_file() else shutil.which("obscura")


def _environment() -> dict[str, str]:
    """Only what the program needs to run; keys and tokens stay with AgentWeb."""
    names = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "LANG", "SSL_CERT_FILE", "SSL_CERT_DIR", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY")
    return {name: os.environ[name] for name in names if name in os.environ}


def _run(executable: str, url: str, timeout: float, settle: int | None) -> dict:
    command = [executable, "--user-agent", USER_AGENT, "--v8-flags=--max-old-space-size=256"]
    if os.getenv("AGENTWEB_ALLOW_PRIVATE_TARGETS") == "1":
        command.append("--allow-private-network")
    command += ["fetch", "--quiet", "--timeout", str(max(1, int(timeout))), "--eval", _PAGE_SCRIPT]
    if settle is not None:
        command += ["--wait", str(settle)]
    command += ["--", url]
    try:
        # The page ends at its own deadline; the extra seconds cover start and settling.
        completed = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout + 10, env=_environment(), check=False)
    except subprocess.TimeoutExpired as error:
        raise BrowserTimeoutError("Obscura exceeded the page timeout") from error
    except OSError as error:
        raise BrowserActionError(f"Obscura could not be started: {error}") from error
    if completed.returncode != 0:
        lines = completed.stderr.decode("utf-8", errors="replace").strip().splitlines()
        message = lines[0][:300] if lines else f"exit code {completed.returncode}"
        raise (BrowserTimeoutError if "deadline" in message else BrowserActionError)(f"Obscura: {message}")
    try:
        page = json.loads(completed.stdout.decode("utf-8", errors="replace"))
    except ValueError as error:
        raise BrowserActionError("Obscura returned no page") from error
    if not isinstance(page, dict) or not isinstance(page.get("html"), str) or not isinstance(page.get("url"), str):
        raise BrowserActionError("Obscura returned no page")
    return page


def render_page(executable: str, url: str, timeout: float = 15.0) -> dict:
    """Return ``url``, ``title``, and ``html`` of a page after its scripts ran."""
    started = time.monotonic()
    page = _run(executable, url, timeout, None)
    if int(page.get("size") or 0) < _THIN_TEXT and time.monotonic() - started < timeout / 2:  # some pages fill in their content late
        try:
            later = _run(executable, url, timeout, 3)
        except (BrowserActionError, BrowserTimeoutError):
            return page
        if int(later.get("size") or 0) > int(page.get("size") or 0):
            return later
    return page


def _build() -> tuple[str, str]:
    machine = {"amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine().lower(), platform.machine().lower())
    build = _BUILDS.get((platform.system().lower(), machine))
    if build is None:
        raise RuntimeError(f"Obscura has no build for {platform.system()} {machine}")
    return build


def _unpack(name: str, archive: Path, target: Path) -> None:
    """Copy the known files only, so an archive cannot write anywhere else."""
    def place(filename: str, source) -> None:
        # Replace whole files, so a running AgentWeb never starts half of one.
        descriptor, temporary = tempfile.mkstemp(dir=target)
        with os.fdopen(descriptor, "wb") as handle:
            shutil.copyfileobj(source, handle, 1_048_576)
        os.chmod(temporary, stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)
        os.replace(temporary, target / filename)

    if name.endswith(".zip"):
        with zipfile.ZipFile(archive) as opened:
            for entry in opened.infolist():
                if Path(entry.filename).name in _FILES:
                    with opened.open(entry) as source:
                        place(Path(entry.filename).name, source)
    else:
        with tarfile.open(archive, mode="r:gz") as opened:
            for entry in opened:
                if entry.isfile() and Path(entry.name).name in _FILES:
                    place(Path(entry.name).name, opened.extractfile(entry))


def _open_release(url: str):
    return urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=120)


def install(directory: Path | None = None) -> Path:
    """Download the pinned release, verify its checksum, and return the executable.

    Everything is copied in pieces: small servers have little memory to spare.
    """
    name, checksum = _build()
    target = directory or install_directory()
    with tempfile.TemporaryDirectory() as folder:
        archive = Path(folder) / name
        digest = hashlib.sha256()
        with _open_release(f"{_RELEASES}/v{VERSION}/{name}") as response, archive.open("wb") as handle:
            while chunk := response.read(1_048_576):
                digest.update(chunk)
                handle.write(chunk)
        if digest.hexdigest() != checksum:
            raise RuntimeError(f"checksum of {name} does not match; nothing was installed")
        target.mkdir(parents=True, exist_ok=True)
        _unpack(name, archive, target)
    if not (target / _EXECUTABLE).is_file():
        raise RuntimeError(f"{name} does not contain {_EXECUTABLE}")
    return target / _EXECUTABLE


def install_in_background() -> threading.Thread | None:
    """Install a missing Obscura while a hosted server already answers requests.

    This runs on Render, whose dashboard settings can leave out the build step,
    and wherever ``AGENTWEB_OBSCURA_AUTOINSTALL=1`` asks for it.
    """
    wanted = os.getenv("AGENTWEB_OBSCURA_AUTOINSTALL", "1" if os.getenv("RENDER") == "true" else "0") == "1"
    if not wanted or os.getenv("AGENTWEB_OBSCURA", "1") == "0" or find_obscura():
        return None

    def run() -> None:
        global _runtime_executable, _install_problem
        _install_problem = "installation is running"
        try:
            try:
                executable = install()
            except PermissionError:  # the environment is read-only; a private folder is not
                executable = install(Path(tempfile.mkdtemp(prefix="agentweb-obscura-")))
            _runtime_executable, _install_problem = str(executable), None
            print(f"Obscura {VERSION} installed: {executable}", file=sys.stderr, flush=True)
        except Exception as error:
            _install_problem = f"installation failed: {type(error).__name__}: {str(error)[:200]}"
            print(f"Obscura {_install_problem}", file=sys.stderr, flush=True)

    thread = threading.Thread(target=run, name="obscura-install", daemon=True)
    thread.start()
    return thread


def describe() -> str:
    """Tell operators whether pages that need JavaScript can be read."""
    return "available" if find_obscura() else _install_problem or "not installed"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agentweb.obscura", description="Install the Obscura browser for JavaScript pages.")
    parser.add_argument("command", choices=("install", "status"))
    parser.add_argument("--directory", type=Path, help="where to install; set AGENTWEB_OBSCURA_PATH to the executable afterwards")
    arguments = parser.parse_args(argv)
    if arguments.command == "status":
        found = find_obscura()
        print(found or "Obscura is not installed; run: python -m agentweb.obscura install")
        return 0 if found else 1
    try:
        executable = install(arguments.directory)
        version = subprocess.run([str(executable), "--version"], capture_output=True, text=True, timeout=30, check=True, env=_environment()).stdout.strip()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"Obscura was not installed: {error}", file=sys.stderr)
        return 1
    print(f"{version} installed: {executable}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
