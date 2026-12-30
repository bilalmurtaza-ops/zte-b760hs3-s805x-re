#!/usr/bin/env python3
"""Minimal RFC 2131 UDP DHCP responder for headless direct-Ethernet STB bring-up.

Intended strictly for an isolated point-to-point Ethernet link between a host PC
and a single target board (e.g., 169.254.18.117 <-> 169.254.18.50).
Requires administrator/root privileges to bind UDP port 67.
"""

from __future__ import annotations

import argparse
import socket
import struct
import sys

MAGIC_COOKIE = b"\x63\x82\x53\x63"
DHCP_DISCOVER = 1
DHCP_OFFER = 2
DHCP_REQUEST = 3
DHCP_ACK = 5


def parse_options(opt_bytes: bytes) -> dict[int, bytes]:
    opts: dict[int, bytes] = {}
    i = 0
    while i < len(opt_bytes):
        code = opt_bytes[i]
        if code == 0:
            i += 1
            continue
        if code == 255:
            break
        if i + 1 >= len(opt_bytes):
            break
        length = opt_bytes[i + 1]
        opts[code] = opt_bytes[i + 2 : i + 2 + length]
        i += 2 + length
    return opts


def build_dhcp_reply(
    req: bytes,
    msg_type: int,
    server_ip: str,
    offer_ip: str,
    netmask: str,
    lease_seconds: int,
) -> bytes:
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


def run_server(interface_ip: str, client_ip: str, netmask: str, lease_seconds: int) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.bind((interface_ip, 67))
    print(f"DHCP listening on {interface_ip}:67 -> offering {client_ip}/{netmask} (lease {lease_seconds}s)")

    while True:
        data, addr = sock.recvfrom(4096)
        if len(data) < 240 or data[236:240] != MAGIC_COOKIE:
            continue
        opts = parse_options(data[240:])
        msg_type = opts.get(53, b"\x00")[0]
        mac = ":".join(f"{b:02X}" for b in data[28:34])
        if msg_type == DHCP_DISCOVER:
            reply = build_dhcp_reply(data, DHCP_OFFER, interface_ip, client_ip, netmask, lease_seconds)
            sock.sendto(reply, ("255.255.255.255", 68))
            print(f"[DISCOVER] {mac} -> OFFER {client_ip}")
        elif msg_type == DHCP_REQUEST:
            reply = build_dhcp_reply(data, DHCP_ACK, interface_ip, client_ip, netmask, lease_seconds)
            sock.sendto(reply, ("255.255.255.255", 68))
            print(f"[REQUEST]  {mac} -> ACK {client_ip} (from {addr[0]})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Minimal RFC 2131 DHCP responder for direct-Ethernet STB bring-up.")
    parser.add_argument("--interface-ip", required=True, help="Host interface IPv4 to bind (e.g. 169.254.18.117)")
    parser.add_argument("--client-ip", required=True, help="Static IPv4 to assign to the STB (e.g. 169.254.18.50)")
    parser.add_argument("--netmask", default="255.255.0.0", help="Subnet mask (default: 255.255.0.0)")
    parser.add_argument("--lease-time", type=int, default=3600, help="Lease duration in seconds (default: 3600)")
    args = parser.parse_args(argv)
    try:
        run_server(args.interface_ip, args.client_ip, args.netmask, args.lease_time)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0
    except PermissionError as exc:
        print(f"ERROR: Administrator/root privileges required to bind UDP/67: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
