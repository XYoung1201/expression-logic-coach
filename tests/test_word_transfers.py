import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class WordTransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scenes = json.loads((ROOT / "web/catalog.json").read_text(encoding="utf-8"))["scenes"]
        cls.objectives = json.loads(
            (ROOT / "training/objectives.json").read_text(encoding="utf-8")
        )["objectives"]
        cls.transfers = json.loads(
            (ROOT / "training/word-transfers.json").read_text(encoding="utf-8")
        )

    def test_catalog_words_have_one_new_question_and_a_separate_example(self):
        self.assertEqual(set(self.transfers), {scene["id"] for scene in self.scenes})
        self.assertEqual(sum(map(len, self.transfers.values())), 96)
        earlier_prompts = {scene[field] for scene in self.scenes for field in ("opening", "probe", "transfer")}
        earlier_prompts.update(term["challenge"] for scene in self.scenes for term in scene["terms"])
        earlier_prompts.update(item["parallel"]["prompt"] for item in self.objectives.values())
        for scene in self.scenes:
            with self.subTest(scene=scene["id"]):
                words = self.transfers[scene["id"]]
                self.assertEqual(set(words), {term["word"] for term in scene["terms"]})
                for term in scene["terms"]:
                    with self.subTest(word=term["word"]):
                        lesson = words[term["word"]]
                        self.assertEqual(set(lesson), {"objective", "prompt", "example"})
                        self.assertIn(lesson["objective"], self.objectives)
                        prompt, example = lesson["prompt"], lesson["example"]
                        self.assertIsInstance(prompt, str)
                        self.assertIsInstance(example, str)
                        self.assertEqual(prompt.count("？") + prompt.count("?"), 1)
                        self.assertTrue(prompt.endswith("？"))
                        self.assertNotIn(prompt, earlier_prompts)
                        self.assertTrue(example.strip())
                        self.assertLessEqual(len(example), 100)
                        self.assertNotIn(example, prompt)
                        self.assertNotEqual(example, term["example"])
                        earlier_prompts.add(prompt)

    def test_goals_distinguish_reasoning_from_social_expression(self):
        examples = {
            ("coffee", "寒暄"): "word-use",
            ("overtime", "婉拒"): "word-use",
            ("defense", "代表性"): "scope",
            ("defense", "外推"): "scope",
            ("causality", "相关"): "evidence",
            ("causality", "因果"): "causal",
            ("causality", "对照"): "causal",
            ("archive", "证词"): "evidence",
            ("archive", "推断"): "evidence",
        }
        for (scene_id, word), objective in examples.items():
            with self.subTest(scene=scene_id, word=word):
                self.assertEqual(self.transfers[scene_id][word]["objective"], objective)


if __name__ == "__main__":
    unittest.main()
