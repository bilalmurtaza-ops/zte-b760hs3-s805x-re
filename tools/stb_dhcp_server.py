#!/usr/bin/env python3
"""Minimal RFC 2131 UDP DHCP responder for headless direct-Ethernet STB bring-up.

Intended strictly for an isolated point-to-point Ethernet link between a host PC
and a single target board (e.g., 169.254.18.117 <-> 169.254.18.50).

Cross-platform notes:
  - Requires Administrator (Windows) or root / CAP_NET_BIND_SERVICE (Linux/macOS)
    to bind UDP port 67.
  - On Linux, sockets bound to a unicast IP do NOT receive `255.255.255.255`
    broadcasts! This script automatically binds `0.0.0.0:67` on POSIX systems
    and optionally attaches `SO_BINDTODEVICE` when `--iface <eth0>` is supplied.
"""

from __future__ import annotations

import argparse
import errno
import ipaddress
import socket
import struct
import sys

MAGIC_COOKIE = b"\x63\x82\x53\x63"
DHCP_DISCOVER = 1
DHCP_OFFER = 2
DHCP_REQUEST = 3
DHCP_ACK = 5
MIN_BOOTP_LEN = 240


def validate_ipv4(value: str, label: str) -> str:
    """Validate and normalize an IPv4 address string."""
    try:
        return str(ipaddress.IPv4Address(value))
    except ipaddress.AddressValueError as exc:
        raise ValueError(f"Invalid {label} IPv4 address: {value!r}") from exc


def parse_options(opt_bytes: bytes) -> dict[int, bytes]:
    opts: dict[int, bytes] = {}
    i = 0
    n = len(opt_bytes)
    while i < n:
        code = opt_bytes[i]
        if code == 0:
            i += 1
            continue
        if code == 255:
            break
        if i + 1 >= n:
            break
        length = opt_bytes[i + 1]
        if i + 2 + length > n:
            break
        opts[code] = opt_bytes[i + 2 : i + 2 + length]
        i += 2 + length
    return opts


def extract_message_type(opts: dict[int, bytes]) -> int | None:
    """Safely extract DHCP Option 53 (Message Type), returning None if missing/malformed."""
    raw = opts.get(53)
    if not raw or len(raw) < 1:
        return None
    return raw[0]


def build_dhcp_reply(
    req: bytes,
    msg_type: int,
    server_ip: str,
    offer_ip: str,
    netmask: str,
    lease_seconds: int,
) -> bytes:
    if len(req) < 44:
        raise ValueError(f"DHCP request too short ({len(req)} bytes; need at least 44).")
    if lease_seconds <= 0 or lease_seconds > 0xFFFFFFFF:
        raise ValueError(f"lease_seconds must be 1..0xFFFFFFFF, got {lease_seconds}")
    server_ip = validate_ipv4(server_ip, "server")
    offer_ip = validate_ipv4(offer_ip, "client")
    netmask = validate_ipv4(netmask, "netmask")

    xid = req[4:8]
    flags = req[10:12]
    chaddr = req[28:44]
    header = struct.pack(
        "!BBBBIHH4s4s4s4s16s64s128s",
        2,  # BOOTREPLY
        1,  # Ethernet
        6,  # MAC len
        0,  # hops
        struct.unpack("!I", xid)[0],
        0,  # secs
        struct.unpack("!H", flags)[0],
        b"\x00" * 4,
        socket.inet_aton(offer_ip),
        socket.inet_aton(server_ip),
        b"\x00" * 4,
        chaddr,
        b"\x00" * 64,
        b"\x00" * 128,
    )
    opts = bytearray(MAGIC_COOKIE)
    opts += bytes([53, 1, msg_type])
    opts += bytes([54, 4]) + socket.inet_aton(server_ip)
    opts += bytes([51, 4]) + struct.pack("!I", lease_seconds)
    opts += bytes([1, 4]) + socket.inet_aton(netmask)
    opts += bytes([3, 4]) + socket.inet_aton(server_ip)
    opts += bytes([255])
    return header + bytes(opts)


def run_server(
    interface_ip: str,
    client_ip: str,
    netmask: str,
    lease_seconds: int,
    iface: str | None = None,
) -> None:
    interface_ip = validate_ipv4(interface_ip, "interface")
    client_ip = validate_ipv4(client_ip, "client")
    netmask = validate_ipv4(netmask, "netmask")
    if lease_seconds <= 0 or lease_seconds > 0xFFFFFFFF:
        raise ValueError(f"--lease-time must be 1..4294967295, got {lease_seconds}")

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        # Timeout lets Ctrl+C interrupt cleanly on Windows even when idle
        sock.settimeout(0.5)

        if sys.platform == "win32":
            bind_host = interface_ip
            if iface:
                print("NOTE: --iface is ignored on Windows; binding directly to --interface-ip.", file=sys.stderr)
        else:
            # On Linux/macOS, binding a unicast IP drops 255.255.255.255 broadcasts
            bind_host = "0.0.0.0"
            if iface:
                so_bindtodevice = getattr(socket, "SO_BINDTODEVICE", None)
                if so_bindtodevice is not None:
                    sock.setsockopt(socket.SOL_SOCKET, so_bindtodevice, iface.encode("utf-8") + b"\x00")
                else:
                    print(
                        f"NOTE: SO_BINDTODEVICE unavailable on {sys.platform}; listening on 0.0.0.0:67.",
                        file=sys.stderr,
                    )
            else:
                print(
                    "WARNING: --iface not set on a POSIX host. On multi-homed machines "
                    "(e.g. Wi-Fi + Ethernet), 255.255.255.255 DHCP replies may route out the "
                    "default gateway instead of the STB Ethernet link. Pass --iface <eth_dev>.",
                    file=sys.stderr,
                )

        sock.bind((bind_host, 67))
        scope = f" (iface={iface})" if iface and sys.platform != "win32" else ""
        print(
            f"DHCP listening on {bind_host}:67{scope} [server-id={interface_ip}] "
            f"-> offering {client_ip}/{netmask} (lease {lease_seconds}s)",
            flush=True,
        )

        while True:
            try:
                data, addr = sock.recvfrom(4096)
            except socket.timeout:
                continue
            if len(data) < MIN_BOOTP_LEN or data[236:240] != MAGIC_COOKIE:
                continue
            opts = parse_options(data[240:])
            msg_type = extract_message_type(opts)
            if msg_type is None:
                continue
            mac = ":".join(f"{b:02X}" for b in data[28:34])
            if msg_type == DHCP_DISCOVER:
                reply = build_dhcp_reply(data, DHCP_OFFER, interface_ip, client_ip, netmask, lease_seconds)
                sock.sendto(reply, ("255.255.255.255", 68))
                print(f"[DISCOVER] {mac} -> OFFER {client_ip}", flush=True)
            elif msg_type == DHCP_REQUEST:
                reply = build_dhcp_reply(data, DHCP_ACK, interface_ip, client_ip, netmask, lease_seconds)
                sock.sendto(reply, ("255.255.255.255", 68))
                print(f"[REQUEST]  {mac} -> ACK {client_ip} (from {addr[0]})", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Minimal RFC 2131 DHCP responder for direct-Ethernet STB bring-up.")
    parser.add_argument("--interface-ip", required=True, help="Host interface IPv4 / DHCP server-id (e.g. 169.254.18.117)")
    parser.add_argument("--client-ip", required=True, help="Static IPv4 to assign to the STB (e.g. 169.254.18.50)")
    parser.add_argument("--netmask", default="255.255.0.0", help="Subnet mask (default: 255.255.0.0)")
    parser.add_argument("--lease-time", type=int, default=3600, help="Lease duration in seconds (default: 3600)")
    parser.add_argument(
        "--iface",
        default=None,
        help="Linux network interface name (e.g. eth0, enp3s0) for SO_BINDTODEVICE broadcast scoping",
    )
    args = parser.parse_args(argv)
    try:
        run_server(args.interface_ip, args.client_ip, args.netmask, args.lease_time, iface=args.iface)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0
    except PermissionError as exc:
        print(f"ERROR: Administrator/root privileges required to bind UDP/67: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE:
            print(
                f"ERROR: UDP port 67 is already in use ({exc}). "
                "Stop conflicting DHCP services (e.g., Windows ICS, dnsmasq, systemd-networkd) first.",
                file=sys.stderr,
            )
        else:
            print(f"ERROR: Network error binding UDP/67: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
