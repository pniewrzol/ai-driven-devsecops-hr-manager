"""Validate resolved Compose JSON (stdin); no Docker or third-party dependency."""
import ipaddress
import json
import sys


def validate(config):
    network = config["networks"]["frontend"]
    pools = network["ipam"]["config"]
    if len(pools) != 1:
        raise ValueError("frontend must have exactly one IPv4 IPAM pool")
    pool = pools[0]
    subnet = ipaddress.IPv4Network(pool["subnet"], strict=True)
    dynamic = ipaddress.IPv4Network(pool["ip_range"], strict=True)
    if not dynamic.subnet_of(subnet) or dynamic == subnet:
        raise ValueError("dynamic range must be a proper subset of frontend subnet")
    proxy = ipaddress.IPv4Address(config["services"]["caddy"]["networks"]["frontend"]["ipv4_address"])
    gateway = ipaddress.IPv4Address(pool.get("gateway") or subnet.network_address + 1)
    if gateway not in subnet or gateway in (subnet.network_address, subnet.broadcast_address):
        raise ValueError("invalid frontend gateway")
    if proxy not in subnet or proxy in (subnet.network_address, subnet.broadcast_address, gateway):
        raise ValueError("Caddy must have a usable static frontend address")
    if proxy in dynamic:
        raise ValueError("Caddy address overlaps dynamic pool")
    if gateway in dynamic or subnet.network_address in dynamic or subnet.broadcast_address in dynamic:
        # A pool at the upper end may include the parent broadcast; Docker
        # reserves it. Only reject an overlapping gateway or parent network.
        if gateway in dynamic or subnet.network_address in dynamic:
            raise ValueError("dynamic pool overlaps gateway or network address")
    if dynamic.num_addresses < 4:
        raise ValueError("dynamic range too small")
    trusted = config["services"]["keycloak"]["environment"]["KC_PROXY_TRUSTED_ADDRESSES"]
    if trusted != str(proxy):
        raise ValueError("Keycloak must trust only the static Caddy address")
    for service in ("app", "keycloak"):
        attachment = config["services"][service]["networks"]["frontend"] or {}
        if attachment.get("ipv4_address"):
            raise ValueError("app and keycloak must use dynamic frontend addresses")
    return subnet, dynamic, proxy


def main():
    try:
        subnet, dynamic, proxy = validate(json.load(sys.stdin))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"Invalid frontend IPAM: {exc}", file=sys.stderr)
        return 1
    print(f"Frontend IPAM OK: {subnet}; dynamic {dynamic}; Caddy {proxy}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
