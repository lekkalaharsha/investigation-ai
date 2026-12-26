"""Blocks outbound connections made by this Python process (FR-14.2).

It covers Python sockets, DNS lookups and asyncio. It cannot see native code (libpq, WebView2) or child
processes. Those are covered by loopback-only settings, by the browser arguments and SmartScreen switch in
desktop.py, and by the checks of real processes in tests/test_desktop.py and tests/test_window.py. The
optional firewall rule covers our own programs, not WebView2, which is shared with other apps.
"""

import ipaddress
import sys
from typing import Any

_installed = False


class OutboundBlockedError(ConnectionError):
    """Something tried to reach another machine."""

    def __init__(self) -> None:
        super().__init__("outbound network access is blocked")


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


def _check(address: Any) -> None:
    host = address[0] if isinstance(address, tuple) and address else address
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if not isinstance(host, str) or not is_loopback(host):
        raise OutboundBlockedError


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if event in ("socket.connect", "socket.sendto", "socket.sendmsg"):
        # sendmsg reports None when the socket is already connected, and connect was checked then
        if event == "socket.sendmsg" and args[1] is None:
            return
        _check(args[1])
    elif event == "socket.getaddrinfo":
        if args[0] is not None:
            _check(args[0])
    elif event in ("socket.gethostbyname", "socket.gethostbyaddr"):
        _check(args[0])


def block_outbound() -> None:
    """Permanent for this process: Python audit hooks cannot be removed."""
    global _installed
    if _installed:
        return
    _installed = True
    sys.addaudithook(_hook)
    if sys.platform == "win32":
        # The Windows event loop connects through its own API, which raises no audit event.
        from asyncio import windows_events

        original = windows_events.IocpProactor.connect
        original_sendto = windows_events.IocpProactor.sendto

        def connect(self: Any, conn: Any, address: Any) -> Any:
            _check(address)
            return original(self, conn, address)

        def sendto(self: Any, conn: Any, buf: Any, flags: int = 0, addr: Any = None) -> Any:
            if addr is not None:
                _check(addr)
            return original_sendto(self, conn, buf, flags, addr)

        windows_events.IocpProactor.connect = connect  # type: ignore[method-assign]
        windows_events.IocpProactor.sendto = sendto  # type: ignore[method-assign]
