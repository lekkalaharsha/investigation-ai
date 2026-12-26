"""M0.7 - outbound connections are blocked in the app process and for the whole test run."""

import asyncio
import socket
import sys
import urllib.error
import urllib.request

import pytest

from app.netguard import OutboundBlockedError, is_loopback

OUTSIDE = "192.0.2.1"  # TEST-NET-1, never routable


@pytest.mark.parametrize("host", ["127.0.0.1", "127.8.8.8", "::1", "localhost"])
def test_loopback_hosts(host: str) -> None:
    assert is_loopback(host)


@pytest.mark.parametrize(
    "host", [OUTSIDE, "10.0.0.5", "0.0.0.0", "example.com", "", "127.0.0.1.example.com", "::"]
)
def test_other_hosts_are_not_loopback(host: str) -> None:
    assert not is_loopback(host)


def test_tcp_connect_is_blocked() -> None:
    with socket.socket() as s, pytest.raises(OutboundBlockedError):
        s.connect((OUTSIDE, 443))


def test_connect_ex_is_blocked() -> None:
    with socket.socket() as s, pytest.raises(OutboundBlockedError):
        s.connect_ex((OUTSIDE, 443))


def test_udp_send_is_blocked() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s, pytest.raises(OutboundBlockedError):
        s.sendto(b"x", (OUTSIDE, 53))


def test_dns_lookup_is_blocked() -> None:
    with pytest.raises(OutboundBlockedError):
        socket.getaddrinfo("example.com", 443)


def test_urllib_is_blocked() -> None:
    with pytest.raises(urllib.error.URLError) as e:
        urllib.request.urlopen(f"http://{OUTSIDE}/", timeout=2)
    assert isinstance(e.value.reason, OutboundBlockedError)


def test_asyncio_connect_is_blocked() -> None:
    async def go() -> None:
        await asyncio.wait_for(asyncio.open_connection(OUTSIDE, 443), 3)

    with pytest.raises(OutboundBlockedError):
        asyncio.run(go())


@pytest.mark.skipif(sys.platform != "win32", reason="Windows event loop")
def test_asyncio_udp_is_blocked() -> None:
    async def go() -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setblocking(False)
            await asyncio.get_running_loop().sock_sendto(s, b"x", (OUTSIDE, 53))

    with pytest.raises(OutboundBlockedError):
        asyncio.run(go())


def test_loopback_still_works() -> None:
    with socket.create_server(("127.0.0.1", 0)) as srv, socket.create_connection(srv.getsockname()) as c:
        assert c.getpeername()[0] == "127.0.0.1"
