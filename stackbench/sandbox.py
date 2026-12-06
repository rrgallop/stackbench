from __future__ import annotations

import io
import os
import posixpath
import shutil
import stat
import subprocess
import tarfile
from functools import lru_cache
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE_SANDBOX = REPO_ROOT / "docker" / "Dockerfile.sandbox"
DEFAULT_SANDBOX_IMAGE = os.environ.get("STACKBENCH_SANDBOX_IMAGE", "stackbench-sandbox:py312")


def docker_binary() -> str | None:
    return shutil.which("docker")


@lru_cache(maxsize=4)
def docker_daemon_reachable() -> bool:
    if not docker_binary():
        return False
    try:
        proc = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return proc.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def sandbox_image_exists(image: str = DEFAULT_SANDBOX_IMAGE) -> bool:
    if not docker_daemon_reachable():
        return False
    proc = subprocess.run(
        ["docker", "image", "inspect", image],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0


def build_sandbox_image(image: str = DEFAULT_SANDBOX_IMAGE) -> dict[str, Any]:
    if not docker_daemon_reachable():
        return {"ok": False, "image": image, "error": "docker_daemon_not_reachable"}
    if not DOCKERFILE_SANDBOX.is_file():
        return {"ok": False, "image": image, "error": f"dockerfile_not_found: {DOCKERFILE_SANDBOX}"}
    proc = subprocess.run(
        [
            "docker",
            "build",
            "--network=host",
            "-f",
            str(DOCKERFILE_SANDBOX),
            "-t",
            image,
            str(REPO_ROOT),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return {"ok": False, "image": image, "error": (proc.stderr or proc.stdout)[-1000:]}
    return {"ok": True, "image": image}


def ensure_sandbox_image(image: str = DEFAULT_SANDBOX_IMAGE) -> bool:
    if sandbox_image_exists(image):
        return True
    res = build_sandbox_image(image)
    return bool(res.get("ok"))


def resolve_sandbox_mode(requested: str = "auto", *, image: str = DEFAULT_SANDBOX_IMAGE) -> str:
    mode = (requested or "auto").strip().lower()
    if mode not in {"auto", "docker", "seatbelt"}:
        raise ValueError(f"Unsupported sandbox mode: {requested!r} (choose auto, docker, or seatbelt)")
    if mode == "seatbelt":
        return "seatbelt"
    if mode == "docker":
        if not docker_daemon_reachable():
            raise RuntimeError("Docker sandbox requested but Docker daemon is not reachable")
        if not ensure_sandbox_image(image):
            raise RuntimeError(f"Docker sandbox image {image!r} could not be built")
        return "docker"
    if docker_daemon_reachable() and ensure_sandbox_image(image):
        return "docker"
    return "seatbelt"


def check_sandbox_environment(image: str = DEFAULT_SANDBOX_IMAGE) -> dict[str, Any]:
    daemon_ok = docker_daemon_reachable()
    img_ok = sandbox_image_exists(image) if daemon_ok else False
    return {
        "docker_binary": bool(docker_binary()),
        "docker_daemon_ok": daemon_ok,
        "sandbox_image": image,
        "sandbox_image_built": img_ok,
        "dockerfile_present": DOCKERFILE_SANDBOX.is_file(),
        "effective_auto_mode": "docker" if (daemon_ok and (img_ok or DOCKERFILE_SANDBOX.is_file())) else "seatbelt",
    }


def _rmtree_force(path: Path) -> None:
    def _on_err(func: Any, fpath: str, _exc: Any) -> None:
        try:
            os.chmod(fpath, 0o700)
            func(fpath)
        except OSError:
            pass

    if path.is_symlink() or path.is_file():
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass
        path.unlink(missing_ok=True)
    elif path.is_dir():
        shutil.rmtree(path, onerror=_on_err)


def docker_cp_tar_to_container(container_id: str, tar_bytes: bytes, dest_root: str = "/") -> None:
    proc = subprocess.run(
        ["docker", "cp", "-", f"{container_id}:{dest_root}"],
        input=tar_bytes,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"docker cp into {container_id}:{dest_root} failed: {err}")


def docker_cp_dir_to_container(
    src_dir: Path,
    container_id: str,
    container_dir: str,
    *,
    exclude_names: set[str] | None = None,
) -> None:
    """Stream src_dir into container_dir without host bind mounts (works across all Docker/Colima setups)."""
    prefix = container_dir.strip("/")
    excl = exclude_names or set()
    root = src_dir.resolve()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        if prefix:
            root_info = tarfile.TarInfo(name=prefix)
            root_info.type = tarfile.DIRTYPE
            root_info.mode = 0o755
            tf.addfile(root_info)
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in sorted(dirnames) if d not in excl]
            rel_dir = Path(dirpath).relative_to(root)
            for dname in dirnames:
                rel = rel_dir / dname
                arc = posixpath.join(prefix, *rel.parts) if prefix else posixpath.join(*rel.parts)
                full = Path(dirpath) / dname
                st = os.lstat(full)
                info = tarfile.TarInfo(name=arc)
                info.type = tarfile.DIRTYPE
                info.mode = stat.S_IMODE(st.st_mode)
                info.mtime = int(st.st_mtime)
                tf.addfile(info)
            for fname in sorted(filenames):
                if fname in excl:
                    continue
                rel = rel_dir / fname
                arc = posixpath.join(prefix, *rel.parts) if prefix else posixpath.join(*rel.parts)
                full = Path(dirpath) / fname
                st = os.lstat(full)
                if stat.S_ISLNK(st.st_mode):
                    info = tarfile.TarInfo(name=arc)
                    info.type = tarfile.SYMTYPE
                    info.linkname = os.readlink(full)
                    info.mtime = int(st.st_mtime)
                    tf.addfile(info)
                elif stat.S_ISREG(st.st_mode):
                    data = full.read_bytes()
                    info = tarfile.TarInfo(name=arc)
                    info.size = len(data)
                    info.mode = stat.S_IMODE(st.st_mode)
                    info.mtime = int(st.st_mtime)
                    tf.addfile(info, io.BytesIO(data))
    docker_cp_tar_to_container(container_id, buf.getvalue(), "/")


def docker_cp_files_to_container(
    container_id: str,
    files: dict[str, bytes | Path],
    dest_root: str = "/",
) -> None:
    """Stream explicit container-relative paths (bytes or host Path) into a container."""
    buf = io.BytesIO()
    created_dirs: set[str] = set()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for raw_arc, src in sorted(files.items()):
            arc = raw_arc.lstrip("/")
            parts = arc.split("/")
            for i in range(1, len(parts)):
                d = "/".join(parts[:i])
                if d not in created_dirs:
                    created_dirs.add(d)
                    di = tarfile.TarInfo(name=d)
                    di.type = tarfile.DIRTYPE
                    di.mode = 0o755
                    tf.addfile(di)
            if isinstance(src, Path):
                data = src.read_bytes()
                mode = stat.S_IMODE(os.lstat(src).st_mode)
            else:
                data = src
                mode = 0o644
            info = tarfile.TarInfo(name=arc)
            info.size = len(data)
            info.mode = mode
            tf.addfile(info, io.BytesIO(data))
    docker_cp_tar_to_container(container_id, buf.getvalue(), dest_root)


def docker_sync_container_dir_to_host(container_id: str, container_dir: str, host_dir: Path) -> None:
    """Safely extract container_dir back into host_dir, rejecting path traversal or escaping symlinks."""
    proc = subprocess.run(
        ["docker", "cp", f"{container_id}:{container_dir.rstrip('/')}/.", "-"],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"docker cp from {container_id}:{container_dir} failed: {err}")

    root = host_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    for child in list(root.iterdir()):
        _rmtree_force(child)

    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:*") as tf:
        for member in tf.getmembers():
            rel = member.name
            while rel.startswith("./"):
                rel = rel[2:]
            rel = rel.lstrip("/")
            if not rel or rel == ".":
                continue
            if ".." in Path(rel).parts:
                continue
            target = (root / rel).resolve()
            if not target.is_relative_to(root):
                continue
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                extracted = tf.extractfile(member)
                if extracted is not None:
                    target.write_bytes(extracted.read())
                    os.chmod(target, member.mode & 0o777)
                    if member.mtime:
                        os.utime(target, (member.mtime, member.mtime))
            elif member.issym():
                link_target = member.linkname
                if os.path.isabs(link_target):
                    continue
                resolved_link = (target.parent / link_target).resolve()
                if not resolved_link.is_relative_to(root):
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists() or target.is_symlink():
                    _rmtree_force(target)
                os.symlink(link_target, target)


def docker_read_file_from_container(container_id: str, container_path: str) -> bytes | None:
    proc = subprocess.run(
        ["docker", "cp", f"{container_id}:{container_path}", "-"],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        return None
    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:*") as tf:
        for member in tf.getmembers():
            if member.isfile():
                extracted = tf.extractfile(member)
                if extracted is not None:
                    return extracted.read()
    return None
