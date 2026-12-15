"""The IPv4 subnets this machine is on, offered by the setup wizard as networks to scan."""

import ipaddress
import json

from app.discovery.network_scanner import MAX_HOSTS_PER_SCAN, host_count
from app.discovery.techniques.subprocess_runner import SubprocessRunner, default_subprocess_runner

_VIRTUAL_PREFIXES = ("docker", "br-", "veth", "virbr", "cni", "flannel")


async def local_networks(runner: SubprocessRunner = default_subprocess_runner) -> list[tuple[str, str]]:
    """(interface, cidr) pairs, the interface with the default route first. Container and VM bridges are
    left out. A subnet too large to scan is narrowed to the /24 around this machine's own address."""
    _, addresses, _ = await runner(["ip", "-json", "-4", "addr", "show", "scope", "global"])
    _, routes, _ = await runner(["ip", "-json", "-4", "route", "show", "default"])
    default_interfaces = {route.get("dev") for route in json.loads(routes or "[]")}

    found: list[tuple[str, str]] = []
    for link in json.loads(addresses or "[]"):
        name = link.get("ifname", "")
        if name.startswith(_VIRTUAL_PREFIXES):
            continue
        for address in link.get("addr_info", []):
            interface = ipaddress.ip_interface(f"{address['local']}/{address['prefixlen']}")
            network = interface.network
            if not network.is_private or network.prefixlen >= 31:
                continue
            if host_count(network) > MAX_HOSTS_PER_SCAN:
                network = ipaddress.ip_network(f"{interface.ip}/24", strict=False)
            if (name, str(network)) not in found:
                found.append((name, str(network)))
    return sorted(found, key=lambda item: item[0] not in default_interfaces)
