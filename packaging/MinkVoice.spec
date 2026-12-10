# PyInstaller: build bản Windows dạng thư mục (mở nhanh hơn bản 1 file, ít bị antivirus báo nhầm)
# Chạy: pyinstaller packaging/MinkVoice.spec --noconfirm
import os
from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
hidden = collect_submodules("uvicorn") + ["edge_tts", "gtts", "multipart", "python_multipart", "truststore"]
try:
    import webview  # noqa: F401
    hidden += collect_submodules("webview")
except ImportError:
    pass

a = Analysis(
    [os.path.join(ROOT, "MinkVoice.py")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "minkvoice", "static"), os.path.join("minkvoice", "static")),
           (os.path.join(ROOT, "minkvoice", "fonts"), os.path.join("minkvoice", "fonts"))],
    hiddenimports=hidden,
    excludes=["tkinter", "matplotlib", "numpy", "PIL", "pytest", "IPython", "pandas"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [("X utf8_mode=1", None, "OPTION")],
    exclude_binaries=True,
    name="MinkVoice",
    icon=os.path.join(ROOT, "assets", "MinkVoice.ico"),
    console=False,          # ứng dụng cửa sổ, không hiện màn hình đen
    upx=False,              # không nén UPX: mở nhanh hơn, tránh antivirus báo nhầm
)
coll = COLLECT(exe, a.binaries, a.datas, name="MinkVoice", upx=False)
