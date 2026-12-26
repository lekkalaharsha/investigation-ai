"""The desktop app: `python -m app.desktop`. Opens the window and runs until it is closed."""

import argparse
import ctypes
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from app.config import RESOURCE_ROOT, default_data_root
from app.logging_setup import get_logger
from app.pg.lock import AlreadyRunningError
from app.runtime import Runtime

log = get_logger()

EXIT_FAILED, EXIT_ALREADY_RUNNING = 1, 3
DEV_UI = "http://127.0.0.1:5173"

# WebView2 is Microsoft Edge: switch off its own background traffic and make every other host unresolvable.
_BROWSER_ARGS = " ".join(
    [
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-domain-reliability",
        "--disable-sync",
        "--no-pings",
        '--host-resolver-rules="MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"',
    ]
)


class WindowError(RuntimeError):
    """The window cannot be opened safely."""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="InvestigationAI")
    parser.add_argument("--data-dir", type=Path, help="default: %%LOCALAPPDATA%%\\InvestigationAI")
    parser.add_argument("--dev", action="store_true", help="serve the UI from Vite with live reload")
    parser.add_argument(
        "--headless",
        type=Path,
        metavar="READY_FILE",
        help="no window (tests, evaluation): write the address to this file and stop when it is deleted",
    )
    args = parser.parse_args(argv)
    try:
        runtime = Runtime(args.data_dir or default_data_root())
        runtime.start()
    except AlreadyRunningError:
        _tell(
            "InvestigationAI is already open.\nInvestigationAI ஏற்கனவே திறந்துள்ளது.", quiet=bool(args.headless)
        )
        return EXIT_ALREADY_RUNNING
    except Exception as e:
        _tell_failure(e, quiet=bool(args.headless))
        return EXIT_FAILED
    try:
        if args.headless:
            _wait_headless(runtime, args.headless)
        else:
            _show_window(runtime, dev=args.dev, storage=(args.data_dir or default_data_root()) / "webview")
    except KeyboardInterrupt:
        pass
    except Exception as e:
        log.exception("window_failed")
        _tell_failure(e, quiet=bool(args.headless))
        return EXIT_FAILED
    finally:
        runtime.stop()
    return 0


def _tell_failure(e: Exception, *, quiet: bool) -> None:
    # Our own messages are safe to show; anything else is reduced to its type.
    ours = type(e).__module__.startswith("app.") or isinstance(e, WindowError)
    reason = str(e) if ours else type(e).__name__
    _tell(f"InvestigationAI could not start.\nInvestigationAI தொடங்க முடியவில்லை.\n\n{reason}", quiet=quiet)


def _wait_headless(runtime: Runtime, ready_file: Path) -> None:
    tmp = ready_file.with_suffix(".tmp")
    tmp.write_text(json.dumps({"port": runtime.port, "launch_token": runtime.launch_token}), encoding="ascii")
    tmp.replace(ready_file)
    while ready_file.exists():
        time.sleep(0.1)


def _switch_off_smartscreen() -> None:
    """SmartScreen sends what it checks to Microsoft, and browser arguments do not stop it.

    This does not stop every connection of the shared WebView2: see tests/test_window.py.

    pywebview has no option for it. This runs before the first page loads; if it fails, no page loads.
    """
    from webview.platforms.edgechromium import EdgeChrome

    edge: Any = EdgeChrome
    original = edge.on_webview_ready

    def on_webview_ready(self: Any, sender: Any, args: Any) -> None:
        if args.IsSuccess:
            settings = sender.CoreWebView2.Settings
            settings.IsReputationCheckingRequired = False
            if settings.IsReputationCheckingRequired:
                raise WindowError("SmartScreen could not be switched off")
            log.info("smartscreen_off")
        original(self, sender, args)

    edge.on_webview_ready = on_webview_ready


def _show_window(runtime: Runtime, *, dev: bool, storage: Path) -> None:
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = _BROWSER_ARGS
    import webview
    from webview.platforms import winforms

    if winforms.renderer != "edgechromium":
        # pywebview would silently use Internet Explorer, where none of the offline settings apply.
        raise WindowError("Microsoft Edge WebView2 Runtime is missing on this computer. Install it first.")

    vite = None
    if dev:
        npm = "npm.cmd" if sys.platform == "win32" else "npm"
        vite = subprocess.Popen(  # noqa: S603 - fixed command, developer machine only
            [npm, "run", "dev"],
            cwd=RESOURCE_ROOT / "frontend",
            env={**os.environ, "IAI_BACKEND": runtime.origin},
        )
        _wait_for_vite()
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True  # audit export
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
        # The part after # stays in the window; it is never sent with a request.
        window = webview.create_window(
            "InvestigationAI",
            f"{DEV_UI if dev else runtime.origin}/#{runtime.launch_token}",
            width=1280,
            height=820,
            min_size=(960, 640),
            text_select=True,
            js_api=WindowApi(),
        )
        if window is None:
            raise RuntimeError("the window could not be created")
        window.events.loaded += lambda: log.info("window_loaded")
        _switch_off_smartscreen()
        webview.start(gui="edgechromium", private_mode=True, storage_path=str(storage), debug=dev)
    finally:
        if vite:
            subprocess.run(  # noqa: S603 - npm starts node as a child, so end the whole tree we started
                ["taskkill", "/T", "/F", "/PID", str(vite.pid)],  # noqa: S607
                check=False,
                capture_output=True,
            )


class WindowApi:
    """What the page may ask the window for. Only the folder dialog: the officer picks by hand (FR-2.2)."""

    def pick_folder(self) -> str | None:
        import webview

        chosen = webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER)
        return chosen[0] if chosen else None


def _wait_for_vite() -> None:
    for _ in range(150):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", 5173)) == 0:
                return
        time.sleep(0.2)


def _tell(message: str, *, quiet: bool) -> None:
    if quiet or sys.platform != "win32":
        print(message.encode("ascii", "replace").decode(), file=sys.stderr)
    else:
        ctypes.windll.user32.MessageBoxW(None, message, "InvestigationAI", 0x40)


if __name__ == "__main__":
    sys.exit(main())
