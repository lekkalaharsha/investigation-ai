# PyInstaller build of the Windows app:  make package  ->  dist/InvestigationAI/
# Run `make ui` first. PostgreSQL comes from vendor/pgsql; llama.cpp from vendor/llama if it is there.
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent
datas = [
    (str(ROOT / "config"), "config"),
    (str(ROOT / "frontend" / "dist"), "frontend/dist"),
    (str(ROOT / "backend" / "app" / "migrations"), "app/migrations"),
    *collect_data_files("docx"),
    *collect_data_files("fpdf"),
    *collect_data_files("tzdata"),
]
# Only what the server needs: the download also carries pgAdmin, documentation and headers.
for part in ("bin", "lib", "share"):
    datas.append((str(ROOT / "vendor" / "pgsql" / part), f"vendor/pgsql/{part}"))
if (ROOT / "vendor" / "llama").is_dir():
    datas.append((str(ROOT / "vendor" / "llama"), "vendor/llama"))
binaries = []
hidden = [*collect_submodules("app"), *collect_submodules("uvicorn")]
for package in ("psycopg", "psycopg_binary", "argon2", "webview", "uharfbuzz", "alembic"):
    d, b, h = collect_all(package)
    datas, binaries, hidden = datas + d, binaries + b, hidden + h


def analyse(entry):
    return Analysis(
        [str(ROOT / "deploy" / entry)],
        pathex=[str(ROOT / "backend")],
        datas=datas,
        binaries=binaries,
        hiddenimports=hidden,
        excludes=["pytest", "playwright", "mypy", "ruff"],
    )


app, reader = analyse("app_entry.py"), analyse("reader_entry.py")
app_exe = EXE(PYZ(app.pure), app.scripts, [], exclude_binaries=True, name="InvestigationAI", console=False, upx=False)
# A second program with a console (never shown): a windowed one has no standard input to receive the request on.
reader_exe = EXE(
    PYZ(reader.pure), reader.scripts, [], exclude_binaries=True, name="InvestigationAI-reader", console=True, upx=False
)
COLLECT(app_exe, app.binaries, app.datas, reader_exe, reader.binaries, reader.datas, name="InvestigationAI", upx=False)
