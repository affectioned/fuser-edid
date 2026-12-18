#!/usr/bin/env python3
"""Inspect EDID files and send them to a video fuser's preset slot over serial.

Protocol (from static analysis of a Windows "EDID Injector" utility):
    115200 8N1
    request: AA 55 00 01 01 <slot> <256 bytes of EDID> 5A  (60-byte chunks)
    reply:   AA 55 0A 00 02 4F 4B
No read-back command is known.
"""
import argparse
import sys
import time

__version__ = "0.1.1"

BAUD = 115200
EDID_SIZE = 256
CHUNK = 60
CHUNK_DELAY = 0.03
ACK = bytes.fromhex("AA550A00024F4B")
HEADER = bytes.fromhex("00FFFFFFFFFFFF00")
SLOTS = {1: "1920x1080", 2: "2560x1440", 3: "3840x2160", 4: "2560x1080", 5: "3440x1440"}


class FuserError(Exception):
    pass


def validate(edid):
    if len(edid) != EDID_SIZE:
        raise FuserError(f"EDID must be exactly {EDID_SIZE} bytes, got {len(edid)}")
    if edid[:8] != HEADER:
        raise FuserError("bad EDID header")
    if edid[126] > 1:
        raise FuserError(f"EDID declares {edid[126]} extensions; only 1 fits in {EDID_SIZE} bytes")
    for block in range(2 if edid[126] else 1):
        if sum(edid[block * 128:(block + 1) * 128]) % 256:
            raise FuserError(f"bad checksum in block {block}")


def _timing(d):
    clock = int.from_bytes(d[:2], "little") * 10_000
    h_active = d[2] | (d[4] & 0xF0) << 4
    h_blank = d[3] | (d[4] & 0x0F) << 8
    v_active = d[5] | (d[7] & 0xF0) << 4
    v_blank = d[6] | (d[7] & 0x0F) << 8
    total = (h_active + h_blank) * (v_active + v_blank)
    if not total:
        return None
    return h_active, v_active, clock / total, clock / 1e6


def detailed_timings(edid):
    """Detailed timing descriptors of the base block and a CTA-861 extension.
    DisplayID and short video descriptors are not decoded."""
    blocks = [edid[i:i + 18] for i in (54, 72, 90, 108)]
    if edid[126] and edid[128] == 0x02 and edid[130]:
        i = 128 + edid[130]
        while i + 18 <= 255:
            blocks.append(edid[i:i + 18])
            i += 18
    return [t for d in blocks if d[0] or d[1] for t in [_timing(d)] if t]


def build_packet(edid, slot):
    validate(edid)
    if slot not in SLOTS:
        raise FuserError(f"slot must be one of {sorted(SLOTS)}")
    return bytes([0xAA, 0x55, 0x00, 0x01, 0x01, slot]) + bytes(edid) + b"\x5A"


def send(port, packet, sleep=time.sleep):
    """Send a packet on an open serial port and require the acknowledgement."""
    port.reset_input_buffer()
    port.reset_output_buffer()
    for offset in range(0, len(packet), CHUNK):
        chunk = packet[offset:offset + CHUNK]
        if port.write(chunk) != len(chunk):
            raise FuserError("short write")
        sleep(CHUNK_DELAY)
    reply = port.read(len(ACK))
    if reply != ACK:
        got = reply.hex(" ") if reply else "nothing"
        raise FuserError(f"no acknowledgement (got {got}); treat the write as failed")


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _serial():
    try:
        import serial
        import serial.tools.list_ports
    except ImportError:
        raise FuserError("pyserial is required: python -m pip install pyserial")
    return serial


def cmd_ports(_args):
    for p in _serial().tools.list_ports.comports():
        print(f"{p.device}\t{p.description}")


def cmd_info(args):
    edid = _read(args.file)
    validate(edid)
    print(f"valid, {len(edid)} bytes, {edid[126]} extension(s)")
    for width, height, hz, mhz in detailed_timings(edid):
        print(f"  {width}x{height} @ {hz:.1f} Hz  ({mhz:.1f} MHz)")


def cmd_write(args):
    packet = build_packet(_read(args.file), args.slot)
    print(f"slot {args.slot} ({SLOTS[args.slot]}), {len(packet)}-byte packet")
    if not args.yes:
        print("dry run: nothing sent. Add --yes to overwrite the slot.")
        return
    if not args.port:
        raise FuserError("--port is required with --yes (see the 'ports' command)")
    serial = _serial()
    try:
        with serial.Serial(args.port, BAUD, timeout=3, write_timeout=3) as port:
            send(port, packet)
    except serial.SerialException as error:
        raise FuserError(str(error))
    print("acknowledged. Power-cycle the fuser.")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="fuser-edid", description=__doc__.splitlines()[0])
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("ports", help="list serial ports").set_defaults(func=cmd_ports)
    info = sub.add_parser("info", help="validate an EDID file and show its timings")
    info.add_argument("file")
    info.set_defaults(func=cmd_info)
    write = sub.add_parser("write", help="send an EDID to a slot (dry run unless --yes)")
    write.add_argument("file")
    write.add_argument("--slot", type=int, required=True, choices=sorted(SLOTS))
    write.add_argument("--port", help="e.g. COM14, /dev/ttyUSB0, /dev/cu.wchusbserial*")
    write.add_argument("--yes", action="store_true", help="actually send")
    write.set_defaults(func=cmd_write)
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except (FuserError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
