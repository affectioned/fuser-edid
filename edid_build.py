"""Generate a basic single-timing EDID (CVT reduced blanking) from a few parameters."""
import math

from fuser_edid import EDID_SIZE, HEADER, FuserError


def cvt_rb(width, height, refresh):
    """Return (pixel clock in Hz, h blank, v blank, h front, h sync, v front, v sync)."""
    v_front, min_back = 3, 6
    v_sync = {(16, 9): 5, (4, 3): 4, (16, 10): 6}.get(_aspect(width, height), 10)
    h_period = (1 / refresh - 460e-6) / height
    v_blank = max(math.floor(460e-6 / h_period) + 1, v_front + v_sync + min_back)
    clock = math.floor((width + 160) * (height + v_blank) * refresh / 250_000) * 250_000
    return clock, 160, v_blank, 48, 32, v_front, v_sync


def _aspect(width, height):
    g = math.gcd(width, height)
    return width // g, height // g


def build(width, height, refresh, manufacturer="GEN", product=0x0001,
          week=1, year=2026, name="FUSER"):
    manufacturer = manufacturer.upper()
    if len(manufacturer) != 3 or not all("A" <= c <= "Z" for c in manufacturer):
        raise FuserError("manufacturer must be 3 letters A-Z")
    if not 0 <= product <= 0xFFFF:
        raise FuserError("product code must be 4 hex digits")
    if not 1 <= week <= 53:
        raise FuserError("week must be 1-53")
    if not 1990 <= year <= 2245:
        raise FuserError("year must be 1990-2245")
    if not 1 <= len(name) <= 13 or not name.isascii() or not name.isprintable():
        raise FuserError("name must be 1-13 printable ASCII characters")
    if not 24 <= refresh <= 480:
        raise FuserError("refresh rate must be 24-480 Hz")

    clock, hb, vb, hf, hs, vf, vs = cvt_rb(width, height, refresh)
    if clock > 655_350_000:
        raise FuserError(f"needs {clock / 1e6:.0f} MHz; a basic EDID timing stops at 655 MHz")

    e = bytearray(EDID_SIZE)
    e[:8] = HEADER
    a, b, c = (ord(x) - 64 for x in manufacturer)
    e[8:10] = (a << 10 | b << 5 | c).to_bytes(2, "big")
    e[10:12] = product.to_bytes(2, "little")
    e[16], e[17], e[18], e[19] = week, year - 1990, 1, 4
    w_cm = 60 if width / height < 2 else 80
    h_cm = round(w_cm * height / width)
    e[20:25] = bytes([0xA5, w_cm, h_cm, 120, 0x06])        # digital 8-bit, gamma 2.2
    e[25:35] = bytes.fromhex("ee91a3544c99260f5054")       # sRGB chromaticity
    e[38:54] = b"\x01\x01" * 8                             # no standard timings

    w_mm, h_mm = w_cm * 10, h_cm * 10
    e[54:72] = (clock // 10_000).to_bytes(2, "little") + bytes([
        width & 0xFF, hb & 0xFF, (width >> 8) << 4 | hb >> 8,
        height & 0xFF, vb & 0xFF, (height >> 8) << 4 | vb >> 8,
        hf, hs, (vf & 0x0F) << 4 | vs & 0x0F, 0,
        w_mm & 0xFF, h_mm & 0xFF, (w_mm >> 8) << 4 | h_mm >> 8,
        0, 0, 0x1A])
    e[72:90] = b"\x00\x00\x00\xfc\x00" + (name + "\n").encode()[:13].ljust(13)
    e[90:108] = b"\x00\x00\x00\x10\x00" + bytes(13)
    e[108:126] = b"\x00\x00\x00\x10\x00" + bytes(13)
    e[127] = -sum(e[:127]) % 256
    return bytes(e)
