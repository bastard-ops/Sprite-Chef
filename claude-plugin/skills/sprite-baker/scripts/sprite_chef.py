#!/usr/bin/env python3
"""Install and run the Sprite-Chef baker for any game project. Standard library only.

    python sprite_chef.py doctor                 # what is installed, what is missing
    python sprite_chef.py setup [--ref main] [--src PATH] [--zig]
    python sprite_chef.py run [spritebaker args]  # e.g. run bake -c game/bake.toml --quick
    python sprite_chef.py preview OUT_DIR [-o preview.png] [contact_sheet.py options]
    python sprite_chef.py install-godot GODOT_DIR [--config ../bake.toml]
    python sprite_chef.py install-ci [GAME_DIR] [--config bake.toml] [--ref main]

Everything lives in one folder (default ~/.sprite-chef, override with SPRITE_CHEF_HOME):
    src/        a clone of github.com/bastard-ops/sprite-chef (or --src: your own checkout)
    venv/       Python 3.11+ virtual env with the baker installed in editable mode
    bin/        a `zig cc` wrapper, only when no system C compiler was found
    env.json    settings `run` applies (CC, the source path)

The baker needs Python 3.11+, numpy, Pillow and a C compiler. When no compiler is found
(gcc, clang, cc, or MSVC `cl` on Windows), setup installs Zig from PyPI into the venv and
uses `zig cc`, which needs no admin rights on Windows, macOS or Linux.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

REPO = "https://github.com/bastard-ops/sprite-chef"
HOME = Path(os.environ.get("SPRITE_CHEF_HOME", Path.home() / ".sprite-chef"))
SRC, VENV, BIN, ENV_FILE = HOME / "src", HOME / "venv", HOME / "bin", HOME / "env.json"
WIN = sys.platform == "win32"
HERE = Path(__file__).resolve().parent
MIN_PY = (3, 11)


def log(msg: str):
    print(msg, flush=True)


def sh(cmd, check=True, **kw) -> subprocess.CompletedProcess:
    log("$ " + " ".join(str(c) for c in cmd))
    return subprocess.run([str(c) for c in cmd], check=check, **kw)


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if WIN else "bin/python")


def load_env() -> dict:
    return json.loads(ENV_FILE.read_text()) if ENV_FILE.exists() else {}


def save_env(env: dict):
    HOME.mkdir(parents=True, exist_ok=True)
    ENV_FILE.write_text(json.dumps(env, indent=1))


def src_dir() -> Path:
    return Path(load_env().get("src", SRC))


# ----------------------------------------------------------------- python

def find_python() -> list[str] | None:
    """A Python 3.11+ to build the venv with: this one, py -3.x, python3.1x, or uv."""
    if sys.version_info >= MIN_PY:
        return [sys.executable]
    cands = [["py", f"-3.{m}"] for m in (13, 12, 11)] if WIN else [[f"python3.{m}"] for m in (13, 12, 11)]
    for c in cands:
        if shutil.which(c[0]):
            r = subprocess.run([*c, "-c", "import sys;print(sys.version_info>=(3,11))"], capture_output=True, text=True)
            if r.stdout.strip() == "True":
                return c
    return None


def make_venv():
    if venv_python().exists():
        return
    py = find_python()
    if py:
        sh([*py, "-m", "venv", VENV])
        return
    uv = shutil.which("uv")
    if not uv:
        log("Python 3.11+ not found; installing uv (a Python manager) with pip to fetch one.")
        r = sh([sys.executable, "-m", "pip", "install", "--user", "--quiet", "uv"], check=False)
        uv = shutil.which("uv") if r.returncode == 0 else None
        if not uv:
            r = subprocess.run([sys.executable, "-c", "import uv;print(uv.find_uv_bin())"], capture_output=True, text=True)
            uv = r.stdout.strip() or None
    if not uv:
        raise SystemExit(
            "Need Python 3.11 or later. Install it, then re-run setup:\n"
            "  Windows: winget install -e --id Python.Python.3.12\n"
            "  macOS:   brew install python@3.12   (or the python.org installer)\n"
            "  Linux:   sudo apt install python3.12 python3.12-venv  (or your distro's package)")
    sh([uv, "venv", "--seed", "--python", "3.12", VENV])


# ----------------------------------------------------------------- source

def fetch_source(ref: str):
    """Clone (or update) the baker into HOME/src. Falls back to a zip download without git."""
    if (SRC / ".git").exists() and shutil.which("git"):
        sh(["git", "-C", SRC, "fetch", "--quiet", "origin", ref])
        sh(["git", "-C", SRC, "checkout", "--quiet", "-B", ref, "FETCH_HEAD"])
        return
    if SRC.exists():
        shutil.rmtree(SRC)
    if shutil.which("git"):
        sh(["git", "clone", "--quiet", "--branch", ref, REPO + ".git", SRC])
        return
    url = f"{REPO}/archive/{ref}.zip"
    log(f"git not found; downloading {url}")
    with tempfile.TemporaryDirectory() as tmp:
        z = Path(tmp) / "src.zip"
        urllib.request.urlretrieve(url, z)
        with zipfile.ZipFile(z) as zf:
            zf.extractall(tmp)
        top = next(p for p in Path(tmp).iterdir() if p.is_dir())
        shutil.move(str(top), SRC)


# --------------------------------------------------------------- compiler

def system_compiler() -> str | None:
    if os.environ.get("CC") and shutil.which(os.environ["CC"].split()[0]):
        return os.environ["CC"]
    for c in (["cl"] if WIN else []) + ["gcc", "clang", "cc"]:
        if shutil.which(c):
            return c
    return None


def install_zig() -> str:
    """pip-install Zig into the venv and write a `zig cc` wrapper the baker can use as CC."""
    py = venv_python()
    sh([py, "-m", "pip", "install", "--quiet", "ziglang"])
    r = subprocess.run([str(py), "-c", "import ziglang,pathlib;print(pathlib.Path(ziglang.__file__).parent)"],
                       capture_output=True, text=True, check=True)
    zig = Path(r.stdout.strip()) / ("zig.exe" if WIN else "zig")
    BIN.mkdir(parents=True, exist_ok=True)
    if WIN:
        wrapper = BIN / "zigcc.cmd"
        wrapper.write_text(f'@"{zig}" cc %*\r\n')
    else:
        wrapper = BIN / "zigcc"
        wrapper.write_text(f'#!/bin/sh\nexec "{zig}" cc "$@"\n')
        wrapper.chmod(0o755)
    return str(wrapper)


def run_env() -> dict:
    env = dict(os.environ)
    cfg = load_env()
    if cfg.get("cc") and not os.environ.get("CC"):
        env["CC"] = cfg["cc"]
    env["PYTHONUTF8"] = "1"
    return env


def build_tracer() -> bool:
    r = subprocess.run([str(venv_python()), "-c", "from spritebaker.native import build_library;print(build_library(force=True))"],
                       env=run_env(), capture_output=True, text=True)
    if r.returncode == 0:
        log(f"tracer built: {r.stdout.strip()}")
        return True
    log(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "tracer build failed")
    log(r.stderr)
    return False


# --------------------------------------------------------------- commands

def cmd_setup(a):
    HOME.mkdir(parents=True, exist_ok=True)
    env = load_env()
    if a.src:
        env["src"] = str(Path(a.src).resolve())
    elif not env.get("src") or a.ref:
        env.pop("src", None)
        fetch_source(a.ref or "main")
    env["ref"] = a.ref or env.get("ref", "main")
    save_env(env)
    make_venv()
    py = venv_python()
    sh([py, "-m", "pip", "install", "--quiet", "--upgrade", "pip"], check=False)
    sh([py, "-m", "pip", "install", "--quiet", "-e", src_dir()])

    cc = None if a.zig else system_compiler()
    if cc:
        env.pop("cc", None)
        log(f"C compiler: {cc}")
    save_env(env)
    if cc and build_tracer():
        pass
    else:
        if cc:
            log(f"{cc} could not build the tracer; falling back to zig cc.")
        env["cc"] = install_zig()
        save_env(env)
        log(f"C compiler: zig cc ({env['cc']})")
        if not build_tracer():
            raise SystemExit("Could not build the tracer with any compiler. Use cloud baking (see SKILL.md).")
    cmd_doctor(a)


def cmd_doctor(_a):
    env = load_env()
    py = venv_python()
    log(f"platform      {platform.system()} {platform.machine()}, this python {platform.python_version()}")
    log(f"home          {HOME}")
    log(f"source        {src_dir()}  ({'ok' if (src_dir() / 'spritebaker').exists() else 'missing'})  ref={env.get('ref', '-')}")
    log(f"venv python   {py}  ({'ok' if py.exists() else 'missing'})")
    log(f"compiler      {env.get('cc') or system_compiler() or 'none found'}")
    if not py.exists():
        log("status        NOT READY: run `setup`")
        return 1
    probe = ("import importlib.util as u;from spritebaker import native;"
             "print(native._LIB_PATH.exists(), u.find_spec('spritebaker.web') is not None,"
             " u.find_spec('spritebaker.anim') is not None)")
    r = subprocess.run([str(py), "-c", probe], capture_output=True, text=True, env=run_env())
    if r.returncode:
        log("status        NOT READY: spritebaker does not import\n" + r.stderr)
        return 1
    lib, web, anim = r.stdout.split()
    log(f"tracer lib    {'built' if lib == 'True' else 'not built yet (builds on first bake)'}")
    log(f"features      export-web={web}, animated characters={anim}")
    log("status        READY")
    return 0


def cmd_run(a):
    py = venv_python()
    if not py.exists():
        raise SystemExit("Baker not installed. Run: python sprite_chef.py setup")
    return subprocess.run([str(py), "-m", "spritebaker", *a.args], env=run_env()).returncode


def cmd_preview(a):
    py = venv_python()
    if not py.exists():
        raise SystemExit("Baker not installed. Run: python sprite_chef.py setup")
    return subprocess.run([str(py), str(HERE / "contact_sheet.py"), a.out_dir, a.output, *a.rest]).returncode


def cmd_install_ci(a):
    game = Path(a.game).resolve()
    dest = game / ".github" / "workflows" / "bake-sprites.yml"
    if dest.exists() and not a.force:
        raise SystemExit(f"exists, left alone (use --force): {dest}")
    cfg_path = game / a.config
    if not cfg_path.exists():
        raise SystemExit(f"no {a.config} in {game}; run `run init` first")
    import tomllib
    cfg = tomllib.loads(cfg_path.read_text())
    base = Path(a.config).parent.as_posix()
    models = cfg.get("project", {}).get("models", ["*.py"])
    watch = "\n".join(f'      - "{(base + "/" + m) if base != "." else m}"' for m in models)
    text = (HERE.parent / "templates" / "bake-sprites.yml").read_text()
    text = text.replace("__WATCH__", watch).replace("__CONFIG__", Path(a.config).as_posix()).replace("__REF__", a.ref)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text)
    log(f"wrote {dest}")


def _set_godot_setting(text: str, section: str, key: str, value: str) -> str:
    """Set key=value in a project.godot section, adding the section if needed."""
    lines = text.splitlines()
    head = f"[{section}]"
    if head not in lines:
        return text.rstrip("\n") + f"\n\n{head}\n\n{key}={value}\n"
    i = lines.index(head) + 1
    end = next((j for j in range(i, len(lines)) if lines[j].startswith("[")), len(lines))
    for j in range(i, end):
        if lines[j].split("=", 1)[0].strip() == key:
            lines[j] = f"{key}={value}"
            break
    else:
        while end > i and not lines[end - 1].strip():
            end -= 1
        lines.insert(end, f"{key}={value}")
    return "\n".join(lines) + "\n"


def cmd_install_godot(a):
    """Copy the Sprite Baker addon into a Godot project, enable it and point it at the venv."""
    import re
    game = Path(a.godot).resolve()
    proj = game / "project.godot"
    if not proj.exists():
        raise SystemExit(f"no project.godot in {game}")
    addon_src = src_dir() / "godot" / "addons" / "sprite_baker"
    if not addon_src.exists():
        raise SystemExit("baker source not found; run setup first")
    dest = game / "addons" / "sprite_baker"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(addon_src, dest, ignore=shutil.ignore_patterns("*.uid", "*.import"))
    log(f"copied addon to {dest}")
    text = proj.read_text()
    cfg = "res://addons/sprite_baker/plugin.cfg"
    m = re.search(r"^enabled=PackedStringArray\((.*)\)$", text, re.M)
    if m and cfg not in m.group(1):
        items = m.group(1).strip()
        new = f'enabled=PackedStringArray({items + ", " if items else ""}"{cfg}")'
        text = text[:m.start()] + new + text[m.end():]
    elif not m:
        text = _set_godot_setting(text, "editor_plugins", "enabled", f'PackedStringArray("{cfg}")')
    py = venv_python().as_posix()
    text = _set_godot_setting(text, "sprite_baker", "python", json.dumps(py))
    text = _set_godot_setting(text, "sprite_baker", "config", json.dumps(a.config))
    proj.write_text(text)
    log(f"enabled the addon in {proj}; sprite_baker/python={py}, sprite_baker/config={a.config}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sprite_chef", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup", help="install or update the baker and a compiler")
    s.add_argument("--ref", help="sprite-chef branch or tag (default main)")
    s.add_argument("--src", help="use an existing sprite-chef checkout instead of cloning")
    s.add_argument("--zig", action="store_true", help="use zig cc even if a system compiler exists")
    sub.add_parser("doctor", help="show what is installed")
    r = sub.add_parser("run", help="run `python -m spritebaker ...` with the baker's env")
    r.add_argument("args", nargs=argparse.REMAINDER)
    p = sub.add_parser("preview", help="contact sheet of baked sheets, a few headings each")
    p.add_argument("out_dir")
    p.add_argument("-o", "--output", default="preview.png")
    g = sub.add_parser("install-godot", help="copy the Godot 4 addon into a project and enable it")
    g.add_argument("godot", help="folder holding project.godot")
    g.add_argument("--config", default="../bake.toml", help="bake.toml path relative to the Godot project")
    c = sub.add_parser("install-ci", help="add a GitHub Actions workflow that bakes in the cloud")
    c.add_argument("game", nargs="?", default=".")
    c.add_argument("--config", default="bake.toml", help="bake.toml path relative to the repo root")
    c.add_argument("--ref", default="main")
    c.add_argument("--force", action="store_true")
    a, extra = ap.parse_known_args(argv)
    if extra and a.cmd != "preview":
        ap.error(f"unrecognized arguments: {' '.join(extra)}")
    a.rest = extra
    return {"setup": cmd_setup, "doctor": cmd_doctor, "run": cmd_run, "install-ci": cmd_install_ci, "preview": cmd_preview,
            "install-godot": cmd_install_godot}[a.cmd](a) or 0


if __name__ == "__main__":
    sys.exit(main())
