"""Portable macOS host for the original GameSub VASR worker."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "deps"))
VERSION = "2026.12.06"
BASE = Path.home() / "Library/Application Support/GameSubMac" / VERSION
URL = "https://github.com/liusihang/Veyra-LocalizationPlus/releases/download/localizationplus-db-2026.12.06/"
HASHES = {
    "Radio":"bd0354ce552fdc9053495444c6113f36e3a080a5c6e79662582a5a1c473e438b",
    "Music":"e04c5b6254ad743846d8767e59cca77c48e2b98f21c66d6bc64d442603254269",
    "NPC":"ffcb9cbd7f3548f1867c866df3267e8767f571e00419bdf1a84a4483625679d1",
    "Police":"f2f26763232c27f572bf8f919bece4caed56fe0682bb09cfff35d0f391a97f3a",
}

def emit(event, **fields):
    print(json.dumps(dict(event=event, **fields)), flush=True)

def prepare(base, local):
    base.mkdir(parents=True, exist_ok=True)
    final = base / "GameSub"
    with (base / ".prepare.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if (final / "resources.json").is_file() and (final / ".mac-ready").is_file():
            return final
        if final.exists():
            raise ValueError("资源目录已有不完整的同名库，请移走后重试：" + str(final))
        if shutil.disk_usage(base).free < 15 * 1024**3:
            raise ValueError("准备四库需要至少 15 GiB 可用空间")
        cache = base / "下载"
        cache.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base, prefix=".assembly-") as temp:
            tmp = Path(temp)
            for key, digest in HASHES.items():
                name = f"LocalizationPlus-Database-{key}-{VERSION}.zip"
                archive = (local / name) if local else cache / name
                if not archive.exists() and not local:
                    emit("progress", message=f"正在下载 {key} 字幕库")
                    partial = cache / (name + ".part")
                    subprocess.run(["/usr/bin/curl","-fL","--retry","4","--connect-timeout","20","-C","-","-o",str(partial),URL+name],check=True)
                    archive = partial
                emit("progress", message=f"正在校验 {key} 字幕库")
                with archive.open("rb") as stream:
                    valid = hashlib.file_digest(stream, "sha256").hexdigest() == digest
                if not valid:
                    if not local:
                        archive.unlink()
                    raise ValueError(f"{name} 校验失败，请重试")
                if not local and archive.name.endswith(".part"):
                    archive = archive.rename(cache / name)
                with zipfile.ZipFile(archive) as z:
                    for item in z.infolist():
                        parts = Path(item.filename).parts
                        if not parts or parts[0] != "GameSub" or ".." in parts:
                            raise ValueError("资源包含意外路径")
                    z.extractall(tmp)
            emit("progress", message="正在还原并校验离线指纹索引，首次准备需要几分钟")
            from gamesub.prepare_resources import prepare as restore
            resource = tmp / "GameSub"
            with contextlib.redirect_stdout(sys.stderr):
                restore(resource)
            (resource / ".mac-ready").write_text(VERSION)
            resource.rename(final)
    return final

def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--base", type=Path, default=BASE)
    p.add_argument("--archives", type=Path)
    p.add_argument("--prepare-only", action="store_true")
    args = p.parse_args()
    os.environ.setdefault("NUMBA_CACHE_DIR",str(args.base/"jit-cache"))
    bundled = ROOT / "GameSub"
    root = bundled if (bundled / ".mac-ready").is_file() else prepare(args.base, args.archives or ((ROOT/"数据库安装包") if (ROOT/"数据库安装包").is_dir() else None))
    if args.prepare_only:
        emit("prepared", directory=str(root))
        return 0
    os.environ.setdefault("GAMESUB_GROUPED_COMPAT", "process")
    from gamesub.veyra_worker import run
    return run(None, None, str(root/"resources.json"), "zh-Hans")

if __name__ == "__main__":
    def stop(signum, frame):
        raise SystemExit(128 + signum)
    signal.signal(signal.SIGTERM, stop)
    try:
        sys.exit(main())
    except Exception as exc:
        emit("error", message=str(exc))
        sys.exit(1)
