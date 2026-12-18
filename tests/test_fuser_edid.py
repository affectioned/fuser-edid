import contextlib
import io
import os
import tempfile
import unittest

import edid_build
import fuser_edid as fe


def make_edid():
    edid = bytearray(256)
    edid[:8] = fe.HEADER
    # 2560x1440, 241.5 MHz
    edid[54:62] = bytes([0x56, 0x5E, 0x00, 0xA0, 0xA0, 0xA0, 0x29, 0x50])
    edid[126] = 1
    edid[128] = 0x02
    for start in (0, 128):
        edid[start + 127] = -sum(edid[start:start + 127]) % 256
    return bytes(edid)


class FakePort:
    def __init__(self, reply):
        self.reply, self.sent = reply, []

    def reset_input_buffer(self):
        pass

    def reset_output_buffer(self):
        pass

    def write(self, data):
        self.sent.append(data)
        return len(data)

    def read(self, size):
        return self.reply[:size]


class Tests(unittest.TestCase):
    def test_packet_layout(self):
        edid = make_edid()
        packet = fe.build_packet(edid, 2)
        self.assertEqual(len(packet), 263)
        self.assertEqual(packet[:6], bytes.fromhex("AA5500010102"))
        self.assertEqual(packet[6:262], edid)
        self.assertEqual(packet[-1], 0x5A)

    def test_rejects_bad_input(self):
        good = make_edid()
        for bad in (good[:128], good + bytes(128), b"\x01" + good[1:],
                    good[:127] + bytes([good[127] ^ 1]) + good[128:]):
            with self.assertRaises(fe.FuserError):
                fe.validate(bad)
        with self.assertRaises(fe.FuserError):
            fe.build_packet(good, 6)

    def test_timing_decode(self):
        width, height, hz, _ = fe.detailed_timings(make_edid())[0]
        self.assertEqual((width, height, round(hz)), (2560, 1440, 60))

    def test_send_chunks_and_ack(self):
        packet = fe.build_packet(make_edid(), 1)
        port = FakePort(fe.ACK)
        fe.send(port, packet, sleep=lambda _: None)
        self.assertEqual(b"".join(port.sent), packet)
        self.assertEqual([len(c) for c in port.sent], [60, 60, 60, 60, 23])

    def test_missing_ack_fails(self):
        with self.assertRaises(fe.FuserError):
            fe.send(FakePort(b""), fe.build_packet(make_edid(), 1), sleep=lambda _: None)

    def test_cli_is_dry_run_by_default(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "e.bin")
            with open(path, "wb") as f:
                f.write(make_edid())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = fe.main(["write", path, "--slot", "2", "--port", "no-such-port"])
        self.assertEqual(code, 0)
        self.assertIn("dry run", out.getvalue())




class BuildTests(unittest.TestCase):
    def test_generated_edid_is_valid_and_decodes(self):
        for width, height, refresh in ((1920, 1080, 240), (2560, 1440, 144), (3840, 2160, 60), (3440, 1440, 100)):
            edid = edid_build.build(width, height, refresh)
            fe.validate(edid)
            w, h, hz, _ = fe.detailed_timings(edid)[0]
            self.assertEqual((w, h), (width, height))
            self.assertAlmostEqual(hz, refresh, delta=0.2)

    def test_known_cvt_rb_clock(self):
        self.assertEqual(edid_build.cvt_rb(2560, 1440, 60)[0], 241_500_000)

    def test_rejects_bad_parameters(self):
        for kwargs in ({"manufacturer": "A1"}, {"week": 0}, {"year": 1980}, {"name": ""}, {"product": 0x10000}):
            with self.assertRaises(fe.FuserError):
                edid_build.build(1920, 1080, 60, **kwargs)
        with self.assertRaises(fe.FuserError):
            edid_build.build(2560, 1440, 240)


if __name__ == "__main__":
    unittest.main()
