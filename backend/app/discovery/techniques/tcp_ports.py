import asyncio
import contextlib

COMMON_PORTS: list[int] = [
    22,
    53,  # DNS - see internal notes for why a TCP connect-scan signal was chosen over an active probe
    80,
    443,
    445,
    3000,  # AdGuard Home
    3389,
    5000,
    8006,
    8043,  # Omada Controller (HTTPS)
    8080,
    8123,
    8443,
    8581,  # Homebridge
    8843,  # Omada Controller (HTTPS, alternate)
    5986,  # WinRM (HTTPS)
]


ALL_PORTS: list[int] = list(range(1, 65536))

_HIGH_PORTS = [
    1080, 1194, 1433, 1521, 1723, 1883, 1900, 2049, 2082, 2083, 2086, 2087, 2181, 2375, 2376, 3000, 3001,
    3128, 3306, 3389, 3478, 4369, 4443, 4444, 4500, 4848, 5000, 5001, 5060, 5222, 5353, 5432, 5555, 5601,
    5672, 5683, 5900, 5901, 5984, 5985, 5986, 6000, 6379, 6443, 6881, 7000, 7001, 7070, 7443, 7474, 7547,
    8000, 8001, 8006, 8008, 8009, 8010, 8043, 8060, 8069, 8080, 8081, 8082, 8083, 8088, 8089, 8090, 8091,
    8096, 8112, 8123, 8181, 8200, 8222, 8291, 8333, 8384, 8443, 8444, 8530, 8581, 8686, 8843, 8880, 8883,
    8888, 8920, 8983, 9000, 9001, 9042, 9080, 9090, 9091, 9092, 9100, 9200, 9300, 9418, 9443, 9999, 10000,
    10443, 11211, 15672, 17500, 19999, 25565, 27017, 32400, 49152, 50000, 51413,
]
WIDE_PORTS: list[int] = sorted({*range(1, 1025), *_HIGH_PORTS})
"""What the agents' scan_host checks without nmap: every well-known port plus common home and server
services above 1024 (databases, admin pages, media servers, MQTT, Docker). nmap's own top-1000 list
ships under nmap's licence, so Banana keeps its own."""


async def scan_ports(
    host: str, ports: list[int] | None = None, timeout: float = 0.5, concurrency: int = 256
) -> list[int]:
    """Connect-scan: the small curated list by default, or whatever `ports` says. At most `concurrency`
    sockets are open at once, so a sweep of every port stays well below the file descriptor limit."""
    targets = ports if ports is not None else COMMON_PORTS
    limit = asyncio.Semaphore(concurrency)

    async def check(port: int) -> int | None:
        try:
            async with limit:
                _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=timeout)
        except (OSError, TimeoutError):
            return None
        writer.close()
        with contextlib.suppress(OSError):
            await writer.wait_closed()
        return port

    results = await asyncio.gather(*(check(port) for port in targets))
    return sorted(port for port in results if port is not None)
