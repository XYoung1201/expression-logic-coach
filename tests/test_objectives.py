import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OBJECTIVE_IDS = {
    "causal", "scope", "definition", "evidence", "choice", "mechanism",
    "action", "listening", "narrative", "word-use",
}


class ObjectivesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        curriculum = json.loads(
            (ROOT / "training/objectives.json").read_text(encoding="utf-8")
        )
        cls.curriculum = curriculum
        cls.objectives = curriculum["objectives"]
        cls.scene_lessons = curriculum["scenes"]
        catalog = json.loads((ROOT / "web/catalog.json").read_text(encoding="utf-8"))
        cls.catalog_scenes = {scene["id"]: scene for scene in catalog["scenes"]}

    def assert_text(self, value):
        self.assertIsInstance(value, str)
        self.assertTrue(value.strip())
        self.assertEqual(value, value.strip())

    def assert_one_question(self, prompt):
        self.assertEqual(prompt.count("？") + prompt.count("?"), 1)
        self.assertTrue(prompt.endswith("？"))

    def assert_passage_task(self, prompt):
        # Plain situation, then one request for a few connected sentences.
        self.assertLessEqual(prompt.count("？") + prompt.count("?"), 1)
        self.assertRegex(prompt, r"[两三四五]+句话")

    def test_all_objectives_have_distinct_parallel_exercises(self):
        self.assertEqual(set(self.curriculum), {"objectives", "scenes"})
        self.assertEqual(set(self.objectives), OBJECTIVE_IDS)
        base_prompts = {scene["transfer"] for scene in self.catalog_scenes.values()}
        parallel_prompts = set()
        labels = set()
        for objective_id, objective in self.objectives.items():
            with self.subTest(objective=objective_id):
                self.assertEqual(set(objective), {"label", "criterion", "probe", "parallel"})
                for field in ("label", "criterion", "probe"):
                    self.assert_text(objective[field])
                self.assertEqual(objective["criterion"].count("。"), 1)
                self.assertTrue(objective["criterion"].endswith("。"))
                self.assert_one_question(objective["probe"])
                labels.add(objective["label"])

                parallel = objective["parallel"]
                self.assertEqual(set(parallel), {"prompt", "example"})
                self.assert_text(parallel["prompt"])
                self.assert_text(parallel["example"])
                self.assert_passage_task(parallel["prompt"])
                self.assertNotIn(parallel["prompt"], base_prompts)
                self.assertNotIn(parallel["example"], parallel["prompt"])
                parallel_prompts.add(parallel["prompt"])
        self.assertEqual(len(parallel_prompts), len(OBJECTIVE_IDS))
        self.assertEqual(len(labels), len(OBJECTIVE_IDS))

    def test_all_catalog_transfers_have_a_short_example_and_a_primary_objective(self):
        self.assertEqual(len(self.scene_lessons), 24)
        self.assertEqual(set(self.scene_lessons), set(self.catalog_scenes))
        used_objectives = set()
        for scene_id, lesson in self.scene_lessons.items():
            with self.subTest(scene=scene_id):
                self.assertEqual(set(lesson), {"objective", "example"})
                self.assertIn(lesson["objective"], self.objectives)
                self.assert_passage_task(self.catalog_scenes[scene_id]["transfer"])
                self.assert_text(lesson["example"])
                # A model answer is a short connected passage someone could actually say.
                self.assertLessEqual(len(lesson["example"]), 200)
                used_objectives.add(lesson["objective"])
        self.assertEqual(used_objectives, OBJECTIVE_IDS)

    def test_selected_examples_stay_with_the_transfer_facts(self):
        cases = (
            ("progress", ("讲义", "场地"), ("12份", "3份", "关键数据")),
            ("defense", ("5张", "全校"), ("图书馆", "排队", "都喜欢")),
            ("causality", ("促销", "晴天"), ("邮件", "主页", "促销导致")),
            ("archive", ("钥匙", "名单", "核实"), ("鱼货", "冷库")),
            ("harbor-request", ("备用电", "明晚", "后天"), ("灯油", "小船", "借油")),
        )
        for scene_id, transfer_details, misplaced_details in cases:
            with self.subTest(scene=scene_id):
                example = self.scene_lessons[scene_id]["example"]
                for detail in transfer_details:
                    self.assertIn(detail, example)
                for detail in misplaced_details:
                    self.assertNotIn(detail, example)

    def test_social_examples_use_the_occasion_or_the_other_persons_words(self):
        cases = (
            ("coffee", "作业", ("咖啡", "手冲")),
            ("dinner", "开业", ("新居", "换酒")),
            ("family", "倒垃圾", ("买菜", "群消息", "你不负责")),
        )
        for scene_id, transfer_detail, misplaced_details in cases:
            with self.subTest(scene=scene_id):
                example = self.scene_lessons[scene_id]["example"]
                self.assertIn(transfer_detail, example)
                for detail in misplaced_details:
                    self.assertNotIn(detail, example)


if __name__ == "__main__":
    unittest.main()
