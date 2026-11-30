"""Regression checks for technical gating and blind review accounting."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from pixel_bench import CRITERIA, artwork, blind_pair, reviews, summary, token, write


class StudyTests(unittest.TestCase):
    def test_visible_pixels_and_binary_alpha(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "art.txt").write_text("r = #aa2100\n---\nr.\n", encoding="utf-8")
            image = Image.new("RGBA", (2, 1))
            image.putdata([(170, 33, 0, 255), (1, 2, 3, 0)])
            image.save(root / "art.png")
            brief = {"size": [2, 1], "colors": 2}
            self.assertEqual(artwork(root, brief).getpixel((1, 0)), (0, 0, 0, 0))
            image.putpixel((0, 0), (1, 2, 3, 255))
            image.save(root / "art.png")
            with self.assertRaisesRegex(ValueError, "visible pixels differ"):
                artwork(root, brief)
            image.putpixel((0, 0), (170, 33, 0, 40))
            image.save(root / "art.png")
            with self.assertRaisesRegex(ValueError, "partially transparent"):
                artwork(root, brief)

    def test_opposite_side_assignments_decode_to_the_same_winner(self):
        run = {"id": "fixture"}
        pair = {"id": "pair-1", "a": "alpha", "b": "beta"}
        with tempfile.TemporaryDirectory() as temp:
            paths = []
            for suffix in (0, 1):
                judge = f"judge-{suffix}"
                left, _ = blind_pair(run, pair, judge, suffix)
                path = Path(temp) / f"{judge}.json"
                write(path, {
                    "judge": judge, "alternate": suffix, "reviews": [{
                        "id": token(run, judge, pair)[:16], "winner": "left" if left == pair["b"] else "right",
                        "reason": "Fixture", "scores": {
                            side: dict.fromkeys(CRITERIA, 5) for side in ("left", "right")
                        },
                    }],
                })
                paths.append(path)
            votes = reviews(paths, run, [pair])[pair["id"]]
        self.assertEqual([vote["winner"] for vote in votes], ["b", "b"])

    def test_interval_uses_briefs_and_counts_failed_attempts(self):
        def pair(brief, votes, b_status):
            return {"brief": {"id": brief}, "a": {"status": "complete", "seconds": 2},
                    "b": {"status": b_status}, "reviews": [{"winner": winner} for winner in votes]}

        result = summary([pair("one", ["a", "a", "a", "a"], "complete"),
                          pair("two", ["b"], "complete"), pair("three", [], "failed")])
        self.assertEqual((result["aWins"], result["bWins"]), (4, 1))
        self.assertEqual(result["judgedBriefs"], 2)
        self.assertEqual(result["b"]["failed"], 1)
        self.assertTrue(np.allclose(result["aWinShare90"], [0, 1]))


if __name__ == "__main__":
    unittest.main()
