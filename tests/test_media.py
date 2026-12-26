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


class PhoneIconTest(unittest.TestCase):
    def assert_png(self, url, sizes, opaque=False):
        data = (WEB / url.removeprefix("/")).read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = (int.from_bytes(data[i:i + 4], "big") for i in (16, 20))
        self.assertEqual(f"{width}x{height}", sizes)
        if opaque:
            # Colour type 2 is RGB without alpha; phones fill transparent areas with black.
            self.assertEqual(data[25], 2)

    def test_manifest_icons_match_their_declared_sizes(self):
        manifest = json.loads((WEB / "manifest.webmanifest").read_text(encoding="utf-8"))
        for icon in manifest["icons"]:
            with self.subTest(icon=icon["src"]):
                self.assert_png(icon["src"], icon["sizes"], opaque=icon["purpose"] == "maskable")

    def test_page_links_the_manifest_and_an_opaque_apple_icon(self):
        page = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/manifest.webmanifest"', page)
        self.assertIn('rel="apple-touch-icon" sizes="180x180" href="/icons/apple-touch-icon.png"', page)
        self.assert_png("/icons/apple-touch-icon.png", "180x180", opaque=True)
