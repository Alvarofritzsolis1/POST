"""Keep synthetic tests local, including background tasks using urllib."""
import sys
from urllib.parse import urlsplit


LOCAL = {"localhost", "127.0.0.1", "::1"}
blocked = set()


def local_only(event, args):
    if event == "urllib.Request":
        host = urlsplit(args[0]).hostname
    elif event == "socket.getaddrinfo":
        host = args[0]
    elif event == "socket.connect" and isinstance(args[1], tuple):
        host = args[1][0]
    else:
        return
    if host is not None and host not in LOCAL:
        # Never log hostnames, request bodies, URLs or credentials.
        blocked.add(event)
        raise OSError("External network disabled in synthetic QA")


sys.addaudithook(local_only)


def pytest_terminal_summary(terminalreporter):
    if blocked:
        terminalreporter.write_line("External I/O blocked in synthetic QA: " + ", ".join(sorted(blocked)))


def pytest_report_header(config):
    return "Synthetic QA: loopback only for Python clients"
