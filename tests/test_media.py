from pathlib import Path
import hashlib
import json
import unittest

WEB = Path(__file__).resolve().parents[1] / "web"


class IllustrationTest(unittest.TestCase):
    def test_each_scene_teacher_and_word_has_its_own_bundled_illustration(self):
        catalog = json.loads((WEB / "catalog.json").read_text(encoding="utf-8"))
        expected = [WEB / "media" / "harbor.webp"]
        for scene in catalog["scenes"]:
            art = scene["art"]
            expected.append(WEB / "media" / "scenes" / f"{art}.webp")
            expected.extend(WEB / "media" / "words" / f"{art}-{i}.webp" for i in range(len(scene["terms"])))
        expected.extend(WEB / "media" / "teachers" / f"{teacher['portrait']}.webp" for teacher in catalog["teachers"])

        seen = set()
        for path in expected:
            with self.subTest(file=path.name):
                data = path.read_bytes()
                self.assertEqual(data[:4], b"RIFF")
                self.assertEqual(data[8:12], b"WEBP")
                self.assertEqual(int.from_bytes(data[4:8], "little") + 8, len(data))
                digest = hashlib.sha256(data).digest()
                self.assertNotIn(digest, seen)
                seen.add(digest)
