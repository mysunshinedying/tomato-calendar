"""설치 파일 만들기.

윈도우에서: python packaging/build.py            (파이썬 3.12 x64, NSIS, MinGW-w64 필요)
환경변수:   VERSION=1.0.1   REPO=만든이/저장소   (REPO가 비어 있으면 앱의 업데이트 확인이 꺼진다)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT, OUT, WORK = HERE.parent, HERE.parent / "dist", HERE.parent / "dist" / "work"
APP = json.loads((HERE / "app.json").read_text(encoding="utf-8"))
QT = "6.12.1"
VERSION = os.environ.get("VERSION") or APP["version"]
REPO = os.environ.get("REPO", "")
PYTHON = Path(os.environ.get("WINDOWS_PYTHON") or sys.base_prefix)  # 앱에 넣을 윈도우용 파이썬 3.12
WINDOWS = sys.platform == "win32"
SKIP = {"test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "distutils", "site-packages", "pydoc_data", "venv", "unittest",
        "asyncio", "xmlrpc", "curses", "dbm", "wsgiref", "msilib", "__pycache__"}


def tool(name):
    found = shutil.which(name if WINDOWS else f"x86_64-w64-mingw32-{name}")
    return found or sys.exit(f"{name}을(를) 찾을 수 없습니다. MinGW-w64를 설치해주세요.")


def makensis():
    found = shutil.which("makensis")
    for base in ("ProgramFiles(x86)", "ProgramFiles"):
        path = Path(os.environ.get(base, "")) / "NSIS" / "makensis.exe"
        found = found or (str(path) if path.exists() else None)
    return found or sys.exit("NSIS를 설치해주세요.")


def run(*args, **more):
    subprocess.run([str(a) for a in args], check=True, **more)


def put(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def precompile(folder):
    """.py를 미리 번역한 .pyc로 바꾼다. 켜지는 시간이 줄어든다."""
    run(sys.executable, "-m", "compileall", "-q", "-b", "--invalidation-mode", "unchecked-hash", "-s", folder, folder)
    for f in list(folder.rglob("*.py")):
        f.unlink()
    for f in list(folder.rglob("__pycache__")):
        shutil.rmtree(f)


def qt():
    side = WORK / "qt"
    run(sys.executable, "-m", "pip", "download", "-q", "--no-deps", "--only-binary=:all:", "--platform", "win_amd64",
        "-d", side / "wheels", f"PySide6-Essentials=={QT}", f"shiboken6=={QT}")
    for wheel in (side / "wheels").glob("*.whl"):
        with zipfile.ZipFile(wheel) as z:
            z.extractall(side)
    return side


def bundle(app):
    for n in ("python312.dll", "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        put(PYTHON / n, app / n)
    for n in ("_ctypes", "_socket", "_ssl", "_hashlib", "_sqlite3", "select", "unicodedata", "_queue", "_bz2", "_lzma"):
        put(PYTHON / "DLLs" / f"{n}.pyd", app / "lib" / f"{n}.pyd")
    for pattern in ("libcrypto-3*.dll", "libssl-3*.dll", "libffi-*.dll", "sqlite3.dll"):
        for f in (PYTHON / "DLLs").glob(pattern):
            put(f, app / "lib" / f.name)

    side = qt()
    runtime = r"(msvcp140|vcruntime140)\w*\.dll"
    wanted = {"PySide6": r"(__init__|_config|_git_pyside_version)\.py|Qt(Core|Gui|Widgets)\.pyd|Qt6(Core|Gui|Widgets)\.dll|pyside6\.abi3\.dll|" + runtime,
              "shiboken6": r"(__init__|_config|_git_shiboken_module_version)\.py|Shiboken\.pyd|shiboken6\.abi3\.dll|" + runtime}
    for package, pattern in wanted.items():
        for f in (side / package).iterdir():
            if re.fullmatch(pattern, f.name):
                put(f, app / "lib" / package / f.name)
    for plugin in ("platforms/qwindows", "imageformats/qgif", "imageformats/qico", "imageformats/qjpeg", "imageformats/qwebp",
                   "styles/qmodernwindowsstyle"):
        put(side / "PySide6" / "plugins" / f"{plugin}.dll", app / "lib" / "PySide6" / "plugins" / f"{plugin}.dll")
    precompile(app / "lib")

    std = WORK / "std"
    shutil.copytree(PYTHON / "Lib", std, ignore=lambda d, names: [n for n in names if n in SKIP or (Path(d) / n).is_file() and not n.endswith(".py")])
    precompile(std)
    with zipfile.ZipFile(app / "python312.zip", "w", zipfile.ZIP_STORED) as z:
        for f in sorted(std.rglob("*.pyc")):
            z.write(f, f.relative_to(std))

    package = APP["package"]
    shutil.copytree(ROOT / package, app / "app" / package, ignore=shutil.ignore_patterns("__pycache__"))
    (app / "app" / package / "data" / "version.json").write_text(json.dumps({"version": VERSION, "repo": REPO}), encoding="utf-8")
    (app / "app" / "boot.py").write_text(f"import sys\n\nsys.frozen = True\n\nfrom {package}.main import main\n\nsys.exit(main())\n", encoding="utf-8")
    precompile(app / "app")

    shutil.copytree(ROOT / "licenses", app / "licenses")
    put(ROOT / "LICENSE", app / "licenses" / "LICENSE.txt")
    for name in ("LICENSE.txt", "LICENSE"):
        if (PYTHON / name).exists():
            put(PYTHON / name, app / "licenses" / "Python.txt")
            break


def launcher(app, icon):
    numbers = ",".join((re.findall(r"\d+", VERSION) + ["0", "0", "0"])[:3] + ["0"])
    put(icon, WORK / "app.ico")
    put(HERE / "app.manifest", WORK / "app.manifest")
    (WORK / "app.rc").write_text(f'''#pragma code_page(65001)
1 ICON "app.ico"
1 24 "app.manifest"
1 VERSIONINFO FILEVERSION {numbers} PRODUCTVERSION {numbers} FILEOS 0x40004 FILETYPE 1
{{ BLOCK "StringFileInfo" {{ BLOCK "041204b0" {{
  VALUE "CompanyName", "{APP["maker"]}" VALUE "FileDescription", "{APP["name"]}" VALUE "ProductName", "{APP["name"]}"
  VALUE "FileVersion", "{VERSION}" VALUE "ProductVersion", "{VERSION}" VALUE "OriginalFilename", "{APP["exe"]}.exe" }} }}
  BLOCK "VarFileInfo" {{ VALUE "Translation", 0x412, 1200 }} }}
''', encoding="utf-8")
    run(tool("windres"), "-c", "65001", "app.rc", "app.o", cwd=WORK)
    include = PYTHON / ("include" if (PYTHON / "include").exists() else "Include")
    run(tool("gcc"), "-O2", "-s", "-municode", "-mwindows", f'-DAPPNAME=L"{APP["name"]}"', "-finput-charset=UTF-8", "-I", include,
        HERE / "launcher.c", "app.o", PYTHON / "python312.dll", "-o", app / f"{APP['exe']}.exe", cwd=WORK)


def main():
    if sys.version_info[:2] != (3, 12):
        sys.exit("파이썬 3.12로 실행해주세요.")
    shutil.rmtree(OUT, ignore_errors=True)
    app = WORK / "app"
    app.mkdir(parents=True)
    icon = ROOT / APP["package"] / "data" / "icon.ico"
    bundle(app)
    launcher(app, icon)
    size = sum(f.stat().st_size for f in app.rglob("*") if f.is_file()) // 1024
    setup = OUT / f"{APP['exe']}_Setup_{VERSION}.exe"
    values = {"ID": APP["id"], "EXE": APP["exe"], "NAME": APP["name"], "OLD": APP["old_name"], "VER": VERSION, "RUN": APP["run"], "WHAT": APP["what"],
              "PKG": APP["package"], "MAKER": APP["maker"], "SRC": app, "ICO": icon, "OUT": setup, "SIZE": size}
    nsis = makensis()
    stubs = [Path(nsis).parent / "Stubs", Path("/usr/share/nsis/Stubs")]
    if any((d / "lzma_solid-amd64-unicode").exists() for d in stubs):
        values["X64"] = 1
    run(nsis, "-V2", "-INPUTCHARSET", "UTF8", *[f"-D{k}={v}" for k, v in values.items()], HERE / "setup.nsi")
    with zipfile.ZipFile(setup.with_suffix(".zip"), "w", zipfile.ZIP_STORED) as z:
        z.write(setup, setup.name)
    shutil.rmtree(WORK, ignore_errors=True)
    print(setup)


if __name__ == "__main__":
    main()
