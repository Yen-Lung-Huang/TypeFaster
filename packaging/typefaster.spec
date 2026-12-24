# Builds dist/TypeFaster.exe:  pyinstaller packaging/typefaster.spec
from pathlib import Path

ROOT = Path(SPECPATH).parent  # noqa: F821 - provided by PyInstaller

analysis = Analysis(  # noqa: F821
    [str(ROOT / "run_gui.py")],
    pathex=[str(ROOT)],
    datas=[
        (str(ROOT / "typefaster/core/adaptive/data"), "typefaster/core/adaptive/data"),
        (str(ROOT / "typefaster/gui/assets"), "typefaster/gui/assets"),
    ],
    excludes=["tkinter", "pytest"],
)
exe = EXE(  # noqa: F821
    PYZ(analysis.pure),  # noqa: F821
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="TypeFaster",
    console=False,
    upx=False,
)
