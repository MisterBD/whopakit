# PyInstaller spec for the Whopakit desktop app (one folder: quick start, the graph is not unpacked at each launch).
#
#   python desktop/prepare_payload.py --store store/sameplant.rl --out desktop/build/payload
#   pyinstaller --noconfirm --clean desktop/whopakit.spec      -> dist/Whopakit/ (Windows, Linux) or dist/Whopakit.app
#
# WHOPAKIT_PAYLOAD points at another payload folder. The version comes from VERSION in whopakit_desktop.py.
# The web app modules (app.py, build.py, additives.py, mcp_tools.py, brands.py, cascade_backtest.py) come from the
# repository root; the live agent
# modules stay out (the launcher answers "offline").
import os
import re
import sys

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

HERE = os.path.abspath(SPECPATH)  # noqa: F821 (set by PyInstaller)
ROOT = os.path.dirname(HERE)
PAYLOAD = os.path.abspath(os.environ.get("WHOPAKIT_PAYLOAD") or os.path.join(HERE, "build", "payload"))
with open(os.path.join(HERE, "whopakit_desktop.py"), encoding="utf-8") as _f:
    VERSION = re.search(r'^VERSION = "([0-9.]+)"', _f.read(), re.M).group(1)  # one place: the launcher
NAME = "Whopakit"
for need in ("static", "data", "store/sameplant.rl", "desktop-build.json"):
    if not os.path.exists(os.path.join(PAYLOAD, need)):
        raise SystemExit(f"payload incomplete, {need} missing in {PAYLOAD}: run desktop/prepare_payload.py first")

datas = [
    (os.path.join(PAYLOAD, "static"), "static"),
    (os.path.join(PAYLOAD, "data"), "data"),
    (os.path.join(PAYLOAD, "store"), "store"),
    (os.path.join(PAYLOAD, "agent_schema.json"), "."),
    (os.path.join(PAYLOAD, "desktop-build.json"), "."),
]
datas += copy_metadata("relate-db") + copy_metadata("fastapi") + copy_metadata("pywebview")
hiddenimports = collect_submodules("uvicorn") + ["app", "build", "additives", "mcp_tools", "brands", "cascade_backtest"]
excludes = ["agent_api", "agent_core", "public_agent", "tkinter", "_tkinter", "pytest", "IPython", "pandas", "pyarrow",
            "matplotlib", "PySide2", "PySide6", "PyQt5", "gi", "cefpython3", "webview.platforms.gtk",
            "webview.platforms.cef", "webview.platforms.android"]
if sys.platform == "win32":
    icon = os.path.join(HERE, "icons", "whopakit.ico")
elif sys.platform == "darwin":
    icon = os.path.join(HERE, "icons", "whopakit.icns")
    excludes += ["PyQt6", "qtpy", "webview.platforms.qt", "webview.platforms.winforms", "clr", "pythonnet"]
else:
    icon = None
    excludes += ["webview.platforms.winforms", "webview.platforms.cocoa", "clr", "pythonnet", "objc", "AppKit"]
    # Qt: pywebview needs Widgets + WebEngine only. Without these, PyInstaller would add every QML module (Quick 3D,
    # Controls styles, multimedia, about 250 MB).
    excludes += [f"PyQt6.{m}" for m in (
        "QtQml", "QtQuick", "QtQuickWidgets", "QtQuick3D", "QtMultimedia", "QtMultimediaWidgets", "QtSensors",
        "QtSerialPort", "QtTest", "QtRemoteObjects", "QtTextToSpeech", "QtSpatialAudio", "QtWebSockets",
        "QtStateMachine", "QtBluetooth", "QtNfc", "QtPdf", "QtPdfWidgets", "QtSql", "QtSvgWidgets", "QtDesigner",
        "QtHelp", "QtWebEngineQuick", "QtCharts", "QtDataVisualization", "Qt3DCore")]

a = Analysis(  # noqa: F821
    [os.path.join(HERE, "whopakit_desktop.py")],
    pathex=[ROOT],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)

if sys.platform.startswith("linux"):
    # The GTK theme plugin would drag the build machine's GTK 3 stack into the bundle (it then clashes with the
    # user's own GTK); Qt draws its own widgets without it. libgbm stays the system's (it must match the system's
    # Mesa drivers, and the build machine's copy wants libwayland-server, which PyInstaller leaves out), as in the
    # AppImage exclude list. Chromium UI strings: the app's 8 languages only.
    GTK_ONLY = ("libqgtk3.so", "libgtk-3.so", "libgdk-3.so", "libatk-1.0.so", "libatk-bridge-2.0.so", "libatspi.so",
                "libglycin-2.so", "libgdk_pixbuf-2.0.so", "libcairo-gobject.so", "libepoxy.so", "libgbm.so")
    LOCALES = ("en-US", "en-GB", "fr", "de", "es", "it", "nl", "pl", "pt-PT", "pt-BR")

    def _keep(entry):
        name = entry[0].replace("\\", "/")
        base = name.rsplit("/", 1)[-1]
        if any(base.startswith(g) for g in GTK_ONLY):
            return False
        if "/qtwebengine_locales/" in name and base.endswith(".pak"):
            return base[:-4] in LOCALES
        return True

    a.binaries = [b for b in a.binaries if _keep(b)]
    a.datas = [d for d in a.datas if _keep(d)]
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz, a.scripts,
    [("X utf8", None, "OPTION")],  # UTF-8 mode: app.py reads its JSON files with open() and no encoding (cp1252 on Windows)
    exclude_binaries=True,
    name=NAME,
    console=False,          # no terminal window; logs go to the app data folder
    icon=icon,
    upx=False,
    argv_emulation=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)  # noqa: F821

if sys.platform == "darwin":
    app = BUNDLE(  # noqa: F821
        coll,
        name=f"{NAME}.app",
        icon=icon,
        bundle_identifier="org.whopakit.desktop",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": NAME,
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "LSApplicationCategoryType": "public.app-category.reference",
            "NSCameraUsageDescription": "Whopakit uses the camera only to read a food barcode, on this computer.",
            "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True, "NSAllowsArbitraryLoadsInWebContent": True},
        },
    )
