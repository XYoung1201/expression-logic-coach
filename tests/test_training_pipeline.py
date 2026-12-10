import json
from pathlib import Path
from threading import Thread
import unittest
from urllib.request import urlopen

from coach_engine import Coach
from server import make_server


ROOT = Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT / "web/catalog.json").read_text(encoding="utf-8"))
FIRST = "邮件点击和访问同时增加，所以一定是邮件带来的。"
REVISION = "邮件点击和访问同时增加，但入口也变了，不能仅凭这些数据确认原因。"
REVISED_TASK = "请重讲一句，说明这组观察能把原因确定到什么程度。"


def practice(stage="first", **kwargs):
    history = [
        {"stage": "first", "answer": FIRST, "next": REVISED_TASK},
        {"stage": "retry", "answer": REVISION},
    ]
    index = ("first", "retry", "transfer").index(stage)
    return dict({
        "sceneId": "causality", "teacherId": "zhou", "task": "scene", "word": "相关",
        "stage": stage, "answer": (FIRST, REVISION, "同期变化可能还有其他解释。")[index],
        "history": history[:index],
    }, **kwargs)


class TrainingPipelineTest(unittest.TestCase):
    def setUp(self):
        self.coach = Coach(CATALOG, env={})

    def test_goals_are_public_and_held_out_items_are_private(self):
        server = make_server("127.0.0.1", 0, coach=self.coach)
        with server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with urlopen(f"http://127.0.0.1:{server.server_port}/api/training") as response:
                    public = json.load(response)
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(public["scenes"]["causality"], "causal")
        self.assertIn(public["words"]["bookstore"]["搭话"], public["objectives"])
        self.assertEqual(set(public["objectives"]["causal"]), {"label", "criterion"})
        self.assertNotIn("example", json.dumps(public))

    def test_parallel_scene_and_word_transfer_use_different_tasks(self):
        scene = self.coach.run(practice("retry"))
        parallel = self.coach.run(practice("retry", transferVariant="parallel"))
        self.assertNotEqual(scene["next"], parallel["next"])
        word_tasks = [self.coach.run(practice("retry", task="word", word=word))["next"]
                      for word in ("相关", "因果", "对照", "混杂因素")]
        self.assertEqual(len(set(word_tasks)), 4)
        self.assertNotIn(scene["next"], word_tasks)

    def test_variant_and_support_are_checked_and_older_requests_still_work(self):
        for extra in (
            {"transferVariant": "whatever"}, {"task": "word", "transferVariant": "parallel"},
            {"support": {"hint": "no", "example": False}},
            {"support": {"hint": True}}, {"support": []},
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                self.coach.parse(practice(**extra))
        self.assertIsNone(self.coach.parse(practice()).support)

    def remote(self, responses, **payload):
        requests = []
        def transport(request):
            messages = json.loads(request.data)["messages"]
            requests.append((messages[0]["content"], json.loads(messages[1]["content"])))
            answer = responses[min(len(requests) - 1, len(responses) - 1)]
            return {"choices": [{"message": {"content": json.dumps(answer, ensure_ascii=False)}}]}
        coach = Coach(CATALOG, env={"OPENAI_API_KEY": "unit-key"}, transport=transport)
        return coach.run(practice(provider="openai", **payload)), requests

    def test_retry_quotes_both_versions_and_server_assigns_the_next_question(self):
        wrong = {"previousQuote": "并非学习者原话", "quote": "入口也变了", "feedback": "你补出了同期变化。"}
        right = {**wrong, "previousQuote": "一定是邮件带来的"}
        result, messages = self.remote([wrong, right], stage="retry", transferVariant="parallel")
        self.assertEqual(result["source"], "openai")
        self.assertIn(right["previousQuote"], result["feedback"])
        self.assertEqual(result["next"], self.coach.run(practice("retry", transferVariant="parallel"))["next"])
        self.assertEqual(len(messages), 2)
        self.assertIn("previousQuote", messages[1][0])
        context = messages[0][1]
        self.assertEqual(context["context"]["revision"], REVISED_TASK)
        self.assertEqual(context["objective"]["id"], "causal")
        self.assertNotIn(result["next"], json.dumps(context, ensure_ascii=False))

    def test_first_turn_differentiates_support_without_exposing_the_transfer(self):
        response = {"quote": "一定是邮件带来的", "feedback": "这里从同期变化跳到了因果。", "next": REVISED_TASK}
        support = {"hint": False, "example": True}
        result, requests = self.remote([response], support=support)
        self.assertEqual(result["source"], "openai")
        self.assertEqual(requests[0][1]["support"], support)
        self.assertNotIn("referenceExample", requests[0][1]["context"])
        self.assertNotIn(self.coach.run(practice("retry"))["next"], json.dumps(requests, ensure_ascii=False))

    def test_transfer_uses_only_the_reference_for_the_actual_question(self):
        reply = {"quote":"同期变化", "feedback":"这句保留了原因未定的边界。",
                 "example":"到店人数确实增加了，晴天和促销都可能有影响。", "comparison":"示范指出了题中同时变化的两个因素。"}
        result, requests = self.remote([reply], stage="transfer")
        self.assertEqual(result["source"], "openai")
        self.assertIn("referenceExample", requests[0][1]["context"])
        self.assertIn("参考说法（教练示范，不算你的成绩）", result["feedback"])
        self.assertIn(reply["example"], result["feedback"])
        self.assertEqual(result["next"], "本轮完成。")
        history = practice("transfer")["history"]
        history[-1]["next"] = "旧课程的自定义迁移题。"
        _, legacy = self.remote([reply], stage="transfer", history=history)
        self.assertEqual(legacy[0][1]["context"]["prompt"], history[-1]["next"])
        self.assertNotIn("referenceExample", legacy[0][1]["context"])
