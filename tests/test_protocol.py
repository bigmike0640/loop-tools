"""Parser tests. Every packet here is copied from a real capture
(capture-20261129-214449 and capture-20261129-215518)."""

import unittest

from bridge import Mapper
from nano2 import Axis, Rec, checksum_ok, parse


def h(s: str) -> bytes:
    return bytes.fromhex(s)


REAL_PACKETS = """
01 05 00 04 b2 44|02 05 00 00 00 f9|04 05 00 03 32 c2|01 05 00 00 02 f8|01 05 00 00 07 f3
01 05 00 00 0f eb|01 05 00 00 18 e2|01 05 00 00 29 d1|01 05 00 27 0c c7|01 05 00 27 08 cb
01 05 00 27 04 cf|01 05 00 26 ff d5|01 05 00 26 f8 dc|01 05 00 00 03 f7|01 05 00 00 05 f5
01 05 00 00 1f db|01 05 00 00 3e bc|01 05 00 00 80 7a|01 05 00 00 c6 34|04 05 00 03 3b b9
04 05 00 03 44 b0|04 05 00 03 4f a5|04 05 00 03 5a 9a|04 05 00 03 65 8f|04 05 00 27 08 c8
04 05 00 27 01 cf|04 05 00 26 f7 da|04 05 00 26 ed e4|04 05 00 26 e4 ed|01 05 00 00 00 fa
c9 00 00 00 00 37|04 05 00 00 00 f7|c9 00 00 00 01 36|01 05 00 00 01 f9|01 05 00 04 b3 43
01 05 00 04 b0 46|01 05 00 04 ab 4b
""".replace("\n", "|").strip("|").split("|")


class ParseTests(unittest.TestCase):
    def test_every_real_packet_passes_checksum_and_parses(self):
        for s in REAL_PACKETS:
            self.assertTrue(checksum_ok(h(s)), s)
            self.assertIsNotNone(parse(h(s)), s)

    def test_focus_wheel(self):
        self.assertEqual(parse(h("01 05 00 00 00 fa")), Axis("focus", 0))
        self.assertEqual(parse(h("01 05 00 04 b2 44")), Axis("focus", 1202))
        self.assertEqual(parse(h("01 05 00 27 0c c7")), Axis("focus", 9996))

    def test_zoom_rocker(self):
        self.assertEqual(parse(h("04 05 00 03 32 c2")), Axis("zoom", 818))
        self.assertEqual(parse(h("04 05 00 27 08 c8")), Axis("zoom", 9992))

    def test_channel_2(self):
        self.assertEqual(parse(h("02 05 00 00 00 f9")), Axis("iris", 0))

    def test_rec(self):
        self.assertEqual(parse(h("c9 00 00 00 01 36")), Rec(True))
        self.assertEqual(parse(h("c9 00 00 00 00 37")), Rec(False))

    def test_rejects_bad_input(self):
        self.assertIsNone(parse(h("01 05 00 04 b2 45")))   # bad checksum
        self.assertIsNone(parse(h("01 05 00 04 b2")))      # short
        self.assertIsNone(parse(h("08 05 00 00 00 f3")))   # unknown channel, valid checksum
        self.assertIsNone(parse(b""))


class FakePad:
    def __init__(self):
        self.sent = []

    def send(self, state, buttons):
        self.sent.append((dict(state), set(buttons)))


class MapperTests(unittest.TestCase):
    CFG = {"axes": {"focus": {"output": "left_x"}, "zoom": {"output": "left_trigger", "invert": True},
                    "iris": {"output": "none"}},
           "rec": {"button": "A", "mode": "hold"}}

    def test_axis_scaling(self):
        pad = FakePad()
        m = Mapper(self.CFG, pad)
        m.handle(Axis("focus", 0))
        self.assertEqual(pad.sent[-1][0]["left_x"], -1.0)
        m.handle(Axis("focus", 9999))
        self.assertEqual(pad.sent[-1][0]["left_x"], 1.0)
        m.handle(Axis("zoom", 0))
        self.assertEqual(pad.sent[-1][0]["left_trigger"], 1.0)   # inverted trigger
        n = len(pad.sent)
        m.handle(Axis("iris", 5000))
        self.assertEqual(len(pad.sent), n)                        # unmapped: nothing sent

    def test_status_line(self):
        m = Mapper(self.CFG, FakePad())
        self.assertIn("FOCUS ----", m.status_line())
        m.handle(Axis("focus", 9999))
        m.handle(Rec(True))
        line = m.status_line()
        self.assertIn("FOCUS 9999  [####################]", line)
        self.assertIn("REC ON", line)
        self.assertNotIn("IRIS", line)

    def test_rec_hold(self):
        pad = FakePad()
        m = Mapper(self.CFG, pad)
        m.handle(Rec(True))
        self.assertEqual(pad.sent[-1][1], {"A"})
        m.handle(Rec(False))
        self.assertEqual(pad.sent[-1][1], set())


if __name__ == "__main__":
    unittest.main()
