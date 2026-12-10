import ssl
from importlib.metadata import distribution
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

repo_root = Path.cwd()
# Some approved Python distributions extend SSLContext with a rejection policy
# stored beside ssl.py. Preserve that data in the same frozen stdlib location;
# do not disable verification or silently discard the runtime's trust policy.
ssl_policy = Path(ssl.__file__).with_name("codex-rejected-cas.pem")
ssl_policy_datas = [(str(ssl_policy), ".")] if ssl_policy.is_file() else []
playwright_datas, playwright_binaries, playwright_hidden = collect_all("playwright")
reportlab_datas, reportlab_binaries, reportlab_hidden = collect_all("reportlab")
pdfium_datas, pdfium_binaries, pdfium_hidden = collect_all("pypdfium2")
pdfium_distribution = distribution("pypdfium2")
pdfium_license_datas = []
for distribution_file in pdfium_distribution.files or []:
    normalized = str(distribution_file).replace("\\", "/")
    marker = ".dist-info/licenses/"
    if marker in normalized:
        relative_license = Path(normalized.split(marker, 1)[1])
        destination = Path("third-party-licenses/pypdfium2") / relative_license.parent
        pdfium_license_datas.append(
            (str(pdfium_distribution.locate_file(distribution_file)), str(destination))
        )

analysis = Analysis(
    [str(repo_root / "backend" / "src" / "job_apply_pro" / "desktop_entry.py")],
    pathex=[str(repo_root / "backend" / "src")],
    binaries=[*playwright_binaries, *reportlab_binaries, *pdfium_binaries],
    datas=[
        *ssl_policy_datas,
        (str(repo_root / "backend" / "alembic.ini"), "."),
        (str(repo_root / "backend" / "migrations"), "migrations"),
        *playwright_datas,
        *reportlab_datas,
        *pdfium_datas,
        *pdfium_license_datas,
    ],
    hiddenimports=[
        *playwright_hidden,
        *reportlab_hidden,
        *pdfium_hidden,
        *collect_submodules("sqlalchemy.dialects.sqlite"),
        *collect_submodules("uvicorn"),
    ],
    excludes=["pytest", "mypy", "ruff"],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="job-apply-pro-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    # Recovery-only Electron startup captures authenticated JSON over redirected
    # stdout. The desktop always uses windowsHide=True, so the console subsystem
    # supplies real pipes without showing a user-facing console window.
    console=True,
)
browser_worker_executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="job-apply-pro-browser-worker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    # JSON-lines RPC requires real stdin/stdout. The parent supplies hidden
    # Windows creation flags and redirected pipes, so no console is displayed.
    console=True,
)
bundle = COLLECT(
    executable,
    browser_worker_executable,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=True,
    name="job-apply-pro-backend",
)
