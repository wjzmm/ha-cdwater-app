"""Install only a new cdwater directory, then drop privileges before serving."""
from __future__ import annotations

import ctypes
import errno
import os
from pathlib import Path
import re
import runpy
import secrets
import socket
import stat
import sys

BASE = Path(__file__).resolve().parent
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
LINK = "_cdwater_link.py"
CONFLICT = "已有 cdwater 集成或文件不完整，已保留原内容。请查看应用文档中的迁移说明。"


def rename_new(parent: int, old: str) -> None:
    """Publish a complete directory without replacing even an empty destination."""
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "linux":
        rename, flag = libc.renameat2, 1  # RENAME_NOREPLACE
    elif sys.platform == "darwin":  # local development
        rename, flag = libc.renameatx_np, 4  # RENAME_EXCL
    else:
        raise RuntimeError("Unsupported platform")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(parent, old.encode(), parent, b"cdwater", flag):
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))


def link(host: str, key: str) -> bytes:
    return (f'# cdwater bundle v1\nHOST = "{host}"\nKEY = "{key}"\n').encode("ascii")


def existing(directory: int, host: str) -> str:
    """Validate metadata as bytes. Never execute code from the mounted volume."""
    try:
        for f in ("__init__.py", "manifest.json", "config_flow.py", "api.py", "sensor.py", LINK):
            if not stat.S_ISREG(os.stat(f, dir_fd=directory, follow_symlinks=False).st_mode):
                raise RuntimeError(CONFLICT)
        fd = os.open(LINK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                raise RuntimeError(CONFLICT)
            entry = f.read(512)
    except OSError:
        raise RuntimeError(CONFLICT) from None
    m = re.search(rb'KEY = "([0-9a-f]{64})"', entry)
    if not m or link(host, m[1].decode("ascii")) != entry:
        raise RuntimeError(CONFLICT)
    return m[1].decode("ascii")


def stage(directory: int, host: str, source: Path) -> str:
    # A private staging directory on the same filesystem makes publication atomic.
    tmp = ".cdwater-install-" + secrets.token_hex(10)
    key = secrets.token_hex(32)
    os.mkdir(tmp, mode=0o700, dir_fd=directory)
    staged = os.open(tmp, DIRECTORY, dir_fd=directory)
    created, folders = [], []
    try:
        for src in sorted(source.rglob("*")):
            name = str(src.relative_to(source))
            if "__pycache__" in src.parts or src.suffix == ".pyc":
                continue
            if src.is_symlink() or src.name == LINK:
                raise RuntimeError("Invalid bundled path")
            if src.is_dir():
                os.mkdir(name, mode=0o755, dir_fd=staged)
                folders.append(name)
                continue
            fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o644, dir_fd=staged)
            created.append(name)
            with os.fdopen(fd, "wb") as f:
                f.write(src.read_bytes())
        fd = os.open(LINK, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=staged)
        created.append(LINK)
        with os.fdopen(fd, "wb") as f:
            f.write(link(host, key))
        if existing(staged, host) != key:
            raise RuntimeError("Incomplete bundle")
        os.fchmod(staged, 0o755)
        rename_new(directory, tmp)
    except BaseException:
        for item in reversed(created):
            os.unlink(item, dir_fd=staged)
        for item in reversed(folders):
            os.rmdir(item, dir_fd=staged)
        os.rmdir(tmp, dir_fd=directory)
        raise
    finally:
        os.close(staged)
    return key


def install(config: Path, host: str, source: Path = BASE / "integration") -> tuple[str, bool]:
    if not re.fullmatch(r"[a-z0-9]{1,48}-cdwater", host):
        raise RuntimeError("未识别 HA 分配的应用主机名，未写入配置。")
    root = os.open(config, DIRECTORY)
    try:
        try:
            os.mkdir("custom_components", mode=0o755, dir_fd=root)
        except FileExistsError:
            pass
        components = os.open("custom_components", DIRECTORY, dir_fd=root)
    finally:
        os.close(root)
    try:
        try:
            old = os.open("cdwater", DIRECTORY, dir_fd=components)
        except FileNotFoundError:
            return stage(components, host, source), True
        try:
            return existing(old, host), False
        finally:
            os.close(old)
    finally:
        os.close(components)


def main() -> None:
    os.umask(0o022)
    key, first = install(Path("/homeassistant"), socket.gethostname())
    if first:
        print("成都自来水集成已安装。请在合适时重启一次 Home Assistant Core，再添加集成。", flush=True)
    else:
        print("沿用现有一体版集成，未覆盖文件。", flush=True)
    # Only the short-lived installer needs to write to the configuration volume.
    for env in ("SUPERVISOR_TOKEN", "HASSIO_TOKEN"):
        os.environ.pop(env, None)
    os.setgroups([])
    os.setgid(65534)
    os.setuid(65534)
    if os.geteuid() != 65534 or os.getegid() != 65534:
        raise RuntimeError("Failed to drop privileges")
    runpy.run_path(str(BASE / "server.py"), init_globals={"SERVICE_KEY": key}, run_name="__main__")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError) as error:
        if isinstance(error, OSError) and error.errno in (errno.ELOOP, errno.ENOTDIR):
            print(CONFLICT, file=sys.stderr)
        else:
            print(f"应用未启动 · {error}", file=sys.stderr)
        sys.exit(1)
