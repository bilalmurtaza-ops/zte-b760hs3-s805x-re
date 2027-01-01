"""Unit tests for tools/stb_dhcp_server.py."""

import socket
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import stb_dhcp_server as dhcp_mod


class TestStbDhcpServer(unittest.TestCase):
    def test_parse_options_and_safe_empty_option_53(self) -> None:
        raw = bytes([53, 0, 55, 2, 1, 3, 255])
        opts = dhcp_mod.parse_options(raw)
        self.assertIsNone(dhcp_mod.extract_message_type(opts))
        self.assertEqual(opts[55], b"\x01\x03")

    def test_parse_options_handles_truncated_length(self) -> None:
        raw = bytes([53, 5, 1])  # claims 5 bytes, only 1 left
        opts = dhcp_mod.parse_options(raw)
        self.assertIsNone(dhcp_mod.extract_message_type(opts))

    def test_build_dhcp_reply_wire_format(self) -> None:
        req = bytearray(240)
        req[4:8] = b"\x12\x34\x56\x78"
        req[10:12] = b"\x80\x00"
        req[28:34] = b"\xaa\xbb\xcc\xdd\xee\xff"
        reply = dhcp_mod.build_dhcp_reply(
            bytes(req),
            dhcp_mod.DHCP_OFFER,
            "169.254.18.117",
            "169.254.18.50",
            "255.255.0.0",
            3600,
        )
        self.assertEqual(reply[0], 2)  # BOOTREPLY
        self.assertEqual(reply[4:8], b"\x12\x34\x56\x78")
        self.assertEqual(reply[16:20], socket.inet_aton("169.254.18.50"))
        self.assertEqual(reply[20:24], socket.inet_aton("169.254.18.117"))
        self.assertEqual(reply[28:34], b"\xaa\xbb\xcc\xdd\xee\xff")
        self.assertEqual(reply[236:240], dhcp_mod.MAGIC_COOKIE)
        opts = dhcp_mod.parse_options(reply[240:])
        self.assertEqual(dhcp_mod.extract_message_type(opts), dhcp_mod.DHCP_OFFER)
        self.assertEqual(struct.unpack("!I", opts[51])[0], 3600)

    def test_validation_rejects_bad_inputs(self) -> None:
        req = b"\x00" * 64
        with self.assertRaises(ValueError):
            dhcp_mod.build_dhcp_reply(b"\x00" * 10, 2, "10.0.0.1", "10.0.0.2", "255.255.255.0", 60)
        with self.assertRaises(ValueError):
            dhcp_mod.build_dhcp_reply(req, 2, "999.0.0.1", "10.0.0.2", "255.255.255.0", 60)
        with self.assertRaises(ValueError):
            dhcp_mod.build_dhcp_reply(req, 2, "10.0.0.1", "10.0.0.2", "255.255.255.0", 0)


if __name__ == "__main__":
    unittest.main()
