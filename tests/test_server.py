from copy import deepcopy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

from coach_engine import Coach
from providers import ProviderAuthError, ProviderError
from server import make_server


CATALOG = {
    "groups": [{"id": "work", "label": "工作表达"}],
    "teachers": [
        {"id": "zhou", "name": "周老师", "role": "结构逻辑", "style": "先找主线和依据"},
        {"id": "lin", "name": "林老师", "role": "倾听共情", "style": "用听众口吻复述"},
        {"id": "qiao", "name": "乔老师", "role": "临场应变", "style": "追问条件变化"},
        {"id": "shen", "name": "沈老师", "role": "概念辨析", "style": "追问概念的反例"},
    ],
    "scenes": [{
        "id": "s07",
        "title": "项目汇报",
        "group": "work",
        "category": "职场",
        "description": "汇报项目状态",
        "listener": "项目负责人",
        "setting": "还剩三份材料",
        "goal": "清楚交代当前风险",
        "opening": "用一小段话说清进展。",
        "probe": "剩余材料会影响什么？",
        "transfer": "你是新接手的人。会前只有五分钟，向同伴交代当日风险。",
        "focus": "把风险和下一步连起来",
        "terms": [
            {"word": "风险", "meaning": "可能发生、会影响结果的情况",
             "example": "三份材料没收到，可能会错过截止时间。",
             "visual": "时钟", "challenge": "说明它什么时候会成为问题"},
            {"word": "优先级", "meaning": "先处理哪件事的顺序",
             "example": "先找缺失材料，再核对格式。",
             "visual": "队列", "challenge": "交代排序的依据"},
        ],
    }],
}
FIRST = "这个会更好，应该没什么风险。"
RETRY = "还有三份材料没收到，可能会错过提交。我建议现在确认补齐时间。"
TRANSFER = "还有两份材料没收到，如果五分钟内无法补齐，我先标明缺项。"
REMOTE = {
    "quote": "应该没什么风险",
    "feedback": "作为项目负责人，我听到「应该没什么风险」，但还听不到判断依据。",
    "next": "请重讲一次，补上你判断风险的依据。",
}


def submission(phase="first", **overrides):
    history = [
        {"stage": "first", "answer": FIRST},
        {"stage": "retry", "answer": RETRY, "feedback": "请指出差异。"},
    ]
    index = ("first", "retry", "transfer").index(phase)
    return {
        "sceneId": "s07", "teacherId": "zhou", "word": "风险", "stage": phase,
        "answer": (FIRST, RETRY, TRANSFER)[index], "history": history[:index],
        "provider": "local", "mode": "adaptive", **overrides,
    }


class LocalCoachTest(unittest.TestCase):
    def setUp(self):
        self.coach = Coach(CATALOG, env={})

    def test_first_quotes_the_user_and_focuses_one_revision(self):
        result = self.coach.run(submission())
        self.assertEqual(result["source"], "local")
        self.assertIn(result["quote"], FIRST)
        self.assertTrue(result["quote"])
        self.assertIn("周老师", result["feedback"])
        self.assertIn("重讲", result["next"])
        self.assertNotIn("示范", result["feedback"])

    def test_teacher_roles_and_term_influence_feedback(self):
        results = [
            self.coach.run(submission(teacherId=teacher["id"]))
            for teacher in CATALOG["teachers"]
        ]
        for teacher, result in zip(CATALOG["teachers"], results):
            self.assertIn(teacher["name"], result["feedback"])
        self.assertEqual(len({result["next"] for result in results}), len(results))
        guided = submission(mode="guided", word="优先级")
        self.assertIn("优先级", self.coach.run(guided)["feedback"])

    def test_retry_compares_real_versions_and_transfers(self):
        result = self.coach.run(submission("retry"))
        self.assertIn(result["quote"], RETRY)
        self.assertIn("首答", result["feedback"])
        self.assertIn("重讲", result["feedback"])
        self.assertEqual(result["next"], CATALOG["scenes"][0]["transfer"])

    def test_scene_training_retains_context_during_revision(self):
        scene = CATALOG["scenes"][0]
        for stage in ("first", "retry"):
            result = self.coach.run(submission(stage, task="scene"))
            self.assertIn(scene["listener"], result["feedback"])
            self.assertNotIn(scene["terms"][0]["challenge"], result["feedback"])
        result = self.coach.run(submission(task="scene", answer="还有一张清单没收到。"))
        self.assertIn(scene["focus"].rstrip("。"), result["feedback"] + result["next"])

    def test_social_followup_uses_the_situation_and_simulates_a_listener(self):
        catalog = deepcopy(CATALOG)
        catalog["scenes"][0].update(
            group="social", listener="旧同学小叶",
            focus="聊一件共同经历，留一个容易接的话头。",
            probe="小叶说「最近还行」，你会怎样接下去？",
        )
        coach = Coach(catalog, env={})
        answer = "好久没见，你还记得那次郊游吗？"
        response = coach.run(submission(task="scene", answer=answer, teacherId="qiao"))
        self.assertIn("最近还行", response["next"])
        self.assertNotIn("判断", response["next"])
        response = coach.run(submission(task="scene", answer=answer, teacherId="lin"))
        self.assertIn("模拟", response["feedback"])
        self.assertIn(response["quote"], response["feedback"])
        self.assertIn("小叶", response["feedback"])

    def test_word_transfer_override_does_not_change_scene_transfer(self):
        catalog = deepcopy(CATALOG)
        catalog["scenes"][0]["terms"][0]["transfer"] = "在会场门口说明备选方案。"
        coach = Coach(catalog, env={})
        word = coach.run(submission("retry"))
        scene = coach.run(submission("retry", task="scene"))
        self.assertEqual(word["next"], "在会场门口说明备选方案。")
        self.assertEqual(scene["next"], CATALOG["scenes"][0]["transfer"])

    def test_identical_retry_does_not_invent_an_improvement(self):
        result = self.coach.run(submission("retry", answer=FIRST))
        self.assertIn("两版文字相同", result["feedback"])

    def test_retry_does_not_call_reused_words_new(self):
        result = self.coach.run(submission("retry", answer="没什么风险。"))
        self.assertIn("保留了首答", result["feedback"])

    def test_transfer_closes_with_a_labeled_example(self):
        result = self.coach.run(submission("transfer"))
        self.assertIn(result["quote"], TRANSFER)
        self.assertIn("示范", result["feedback"])
        self.assertIn("不算你的成绩", result["feedback"])
        self.assertIn("如果五分钟内无法补齐", result["feedback"])
        self.assertEqual(result["next"], "本轮完成。")

    def test_scene_transfer_uses_related_words_for_short_and_long_answers(self):
        term_example = CATALOG["scenes"][0]["terms"][0]["example"]
        for answer in (
            "我先标明缺项。",
            "要说明的背景非常多，" * 35 + "。如果还没核对完，我先标明缺项。",
        ):
            with self.subTest(answer=answer[:30]):
                result = self.coach.run(submission("transfer", task="scene", answer=answer))
                self.assertIn("我先标明缺项", result["feedback"])
                self.assertNotIn(term_example, result["feedback"])
                if "如果" in answer:
                    self.assertIn("如果还没核对完，我先标明缺项", result["feedback"])

    def test_simulated_listener_quotes_a_full_line_instead_of_salutation(self):
        answer = "小叶，好久不见！上次你说想学手冲，后来试了吗？"
        feedback = self.coach.run(submission(task="scene", teacherId="lin", answer=answer))
        self.assertEqual(feedback["quote"], "上次你说想学手冲，后来试了吗？")
        self.assertIn("模拟", feedback["feedback"])
        self.assertIn(feedback["quote"], feedback["feedback"])

    def test_validates_stages_and_bounded_input(self):
        invalid = [
            submission("retry", history=[]),
            submission("retry", history=[{"stage": "first", "answer": FIRST, "next": "甲" * 1201}]),
            submission("retry", history=[{"stage": "first", "answer": FIRST, "next": ["修改建议"]}]),
            submission(stage="early"),
            submission(word="陌生词"),
            submission(teacherId="missing"),
            submission(answer="字" * 4001),
            submission(answer="。？！"),
            submission(mode=["guided"]),
            submission(task="other"),
            submission(task=["scene"]),
            submission(provider=["openai"]),
            submission(answer=""),
        ]
        for payload in invalid:
            with self.subTest(payload=payload.keys()):
                with self.assertRaises(ValueError):
                    self.coach.run(payload)


class ProviderTest(unittest.TestCase):
    def test_unconfigured_provider_explains_local_fallback(self):
        result = Coach(CATALOG, env={}).run(submission(provider="openai"))
        self.assertEqual(result["source"], "local")
        self.assertIn("OpenAI", result["fallback"])

    def test_provider_list_exposes_configuration_without_secrets(self):
        coach = Coach(CATALOG, env={"OPENAI_API_KEY": "secret", "OPENAI_MODEL": "unit-test-model"})
        items = {item["id"]: item for item in coach.providers()}
        self.assertTrue(items["local"]["configured"])
        self.assertTrue(items["openai"]["configured"])
        self.assertFalse(items["gemini"]["configured"])
        self.assertEqual(items["openai"]["model"], "unit-test-model")
        self.assertNotIn("secret", json.dumps(items))

    def test_visitor_key_is_used_for_one_request_and_never_echoed(self):
        sent = []

        def transport(request):
            sent.append(request)
            return {"choices": [{"message": {"content": json.dumps(REMOTE, ensure_ascii=False)}}]}

        coach = Coach(CATALOG, env={"DEEPSEEK_API_KEY": "server-test-key"}, transport=transport)
        visitor = "sk-visitor-0123456789"
        result = coach.run(submission(provider="deepseek", apiKey=visitor))
        self.assertEqual(result["source"], "deepseek")
        self.assertEqual(sent[0].get_header("Authorization"), f"Bearer {visitor}")
        self.assertNotIn(visitor, json.dumps(result, ensure_ascii=False))
        self.assertNotIn(visitor, sent[0].data.decode("utf-8"))
        self.assertNotIn(visitor, json.dumps(vars(coach), default=str))
        # Without a visitor key the server's test key is used.
        coach.run(submission(provider="deepseek"))
        self.assertEqual(sent[1].get_header("Authorization"), "Bearer server-test-key")

    def test_visitor_key_works_without_a_server_key_and_bad_keys_fall_back(self):
        def refuse(request):
            raise ProviderAuthError()

        result = Coach(CATALOG, env={}, transport=refuse).run(
            submission(provider="deepseek", apiKey="sk-wrong-000000"))
        self.assertEqual(result["source"], "local")
        self.assertIn("你填写的密钥", result["fallback"])
        self.assertNotIn("sk-wrong", json.dumps(result, ensure_ascii=False))
        for bad in ("short", "has space inside key", 42, "x" * 300):
            with self.subTest(bad=bad), self.assertRaises(ValueError) as caught:
                Coach(CATALOG, env={}).run(submission(provider="deepseek", apiKey=bad))
            self.assertNotIn(str(bad), str(caught.exception))

    def test_default_provider_prefers_the_configured_online_model(self):
        self.assertEqual(Coach(CATALOG, env={}).default_provider(), "local")
        self.assertEqual(Coach(CATALOG, env={"DEEPSEEK_API_KEY": "k"}).default_provider(), "deepseek")
        env = {"DEEPSEEK_API_KEY": "k", "OPENAI_API_KEY": "k", "COACH_DEFAULT_PROVIDER": "deepseek"}
        self.assertEqual(Coach(CATALOG, env=env).default_provider(), "deepseek")
        self.assertEqual(Coach(CATALOG, env={"COACH_DEFAULT_PROVIDER": "qwen"}).default_provider(), "local")

    def test_model_feedback_cites_original_words_and_names_at_most_two_issues(self):
        replies = iter([
            {**REMOTE, "feedback": "「这个」指代不清，「更好」没标准，「应该没什么风险」说满了。"},
            {**REMOTE, "feedback": "负责人还听不到判断依据。"},
        ])
        sent = []

        def transport(request):
            sent.append(json.loads(request.data)["messages"][0]["content"])
            return {"choices": [{"message": {"content": json.dumps(next(replies), ensure_ascii=False)}}]}

        result = Coach(CATALOG, env={"OPENAI_API_KEY": "k"}, transport=transport).run(submission(provider="openai"))
        self.assertEqual(result["source"], "openai")
        self.assertIn("听者回声", sent[0])
        self.assertIn("最多指出两处问题", sent[1])
        self.assertTrue(result["feedback"].startswith("听到「应该没什么风险」"))

    def test_official_wire_format_for_each_provider(self):
        serialized = json.dumps(REMOTE, ensure_ascii=False)
        cases = {
            "openai": ("OPENAI_API_KEY", "openai.com", "Authorization",
                       {"choices": [{"message": {"content": serialized}}]}),
            "anthropic": ("ANTHROPIC_API_KEY", "anthropic.com", "X-api-key",
                          {"content": [{"type": "text", "text": serialized}]}),
            "gemini": ("GEMINI_API_KEY", "googleapis.com", "X-goog-api-key",
                       {"candidates": [{"content": {"parts": [{"text": serialized}]}}]}),
            "deepseek": ("DEEPSEEK_API_KEY", "deepseek.com", "Authorization",
                         {"choices": [{"message": {"content": serialized}}]}),
            "qwen": ("DASHSCOPE_API_KEY", "aliyuncs.com", "Authorization",
                     {"choices": [{"message": {"content": serialized}}]}),
        }
        for provider, (env_key, host_suffix, header, response) in cases.items():
            with self.subTest(provider=provider):
                requests = []

                def transport(request):
                    requests.append(request)
                    return response

                coach = Coach(CATALOG, env={env_key: "test-key"}, transport=transport)
                result = coach.run(submission(provider=provider))
                review = result.pop("review")
                self.assertEqual(result, {"source": provider, **REMOTE})
                self.assertIn("checks", review)
                request, = requests
                self.assertEqual(request.type, "https")
                self.assertTrue(request.host.endswith("." + host_suffix))
                self.assertTrue(request.get_header(header).endswith("test-key"))
                self.assertNotIn("test-key", request.full_url)
                self.assertNotIn("test-key", request.data.decode())
                self.assertIn(FIRST, request.data.decode())
                wire = json.loads(request.data)
                if provider == "anthropic":
                    self.assertIn("system", wire)
                    self.assertTrue(request.has_header("Anthropic-version"))
                elif provider == "gemini":
                    self.assertIn("systemInstruction", wire)
                    self.assertEqual(wire["generationConfig"]["responseMimeType"], "application/json")
                else:
                    self.assertEqual(wire["messages"][0]["role"], "system")
                    self.assertEqual(wire["response_format"]["type"], "json_object")

    def test_qwen_mainland_key_uses_the_fixed_china_endpoint(self):
        requests = []

        def transport(request):
            requests.append(request)
            return {"choices": [{"message": {"content": json.dumps(REMOTE)}}]}

        coach = Coach(CATALOG, env={"DASHSCOPE_API_KEY": "test-key", "QWEN_REGION": "cn"},
                      transport=transport)
        result = coach.run(submission(provider="qwen"))
        self.assertEqual(result["source"], "qwen")
        self.assertEqual(requests[0].full_url,
                         "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions")

    def test_single_repair_then_reports_source(self):
        sent = []

        def transport(request):
            sent.append(request)
            result = {**REMOTE, "quote": "用户从没说过这个"} if len(sent) == 1 else REMOTE
            return {"choices": [{"message": {"content": json.dumps(result)}}]}

        coach = Coach(CATALOG, env={"OPENAI_API_KEY": "key"}, transport=transport)
        result = coach.run(submission(provider="openai"))
        self.assertEqual(result["source"], "openai")
        self.assertEqual(len(sent), 2)
        self.assertIn("上一次", sent[-1].data.decode())

    def test_bad_responses_fall_back_after_two_rewrites(self):
        sent = []

        def transport(request):
            sent.append(request)
            return {"choices": [{"message": {"content": "not valid JSON"}}]}

        coach = Coach(CATALOG, env={"OPENAI_API_KEY": "key"}, transport=transport)
        result = coach.run(submission(provider="openai"))
        self.assertEqual(result["source"], "local")
        self.assertIn("本地", result["fallback"])
        self.assertEqual(len(sent), 3)

    def test_network_failure_is_not_retried_and_error_is_hidden(self):
        sent = []

        def transport(request):
            sent.append(request)
            raise ProviderError("upstream echoed secret")

        coach = Coach(CATALOG, env={"OPENAI_API_KEY": "secret"}, transport=transport)
        result = coach.run(submission(provider="openai"))
        self.assertEqual(result["source"], "local")
        self.assertNotIn("secret", result["fallback"])
        self.assertEqual(len(sent), 1)

    def test_prompt_modes_change_instruction_and_phase_context(self):
        sent = []

        def transport(request):
            sent.append(json.loads(request.data))
            return {"choices": [{"message": {"content": json.dumps(REMOTE)}}]}

        coach = Coach(CATALOG, env={"OPENAI_API_KEY": "key"}, transport=transport)
        for mode in ("guided", "adaptive", "open"):
            coach.run(submission(provider="openai", mode=mode))
        instructions = [item["messages"][0]["content"] for item in sent]
        self.assertEqual(len(set(instructions)), 3)
        user_message = sent[0]["messages"][1]["content"]
        self.assertIn(CATALOG["scenes"][0]["terms"][0]["challenge"], user_message)
        self.assertIn(CATALOG["teachers"][0]["style"], user_message)
        self.assertNotIn(CATALOG["scenes"][0]["listener"], user_message)
        self.assertNotIn(CATALOG["scenes"][0]["transfer"], user_message)

    def test_remote_keeps_the_transfer_prompt_and_final_example(self):
        sent = []
        outputs = iter([
            {"quote": "还有三份材料没收到", "feedback": "重讲增加了缺少材料的数量。",
             "previousQuote": "应该没什么风险"},
            {"quote": "我先标明缺项", "feedback": "你明确了补不齐时的做法。",
             "example": "如果开会前补不齐，我先标出缺项。", "comparison": "两种说法都先交代行动的条件。"},
        ])

        def transport(request):
            sent.append(json.loads(json.loads(request.data)["messages"][1]["content"]))
            return {"choices": [{"message": {"content": json.dumps(next(outputs))}}]}

        coach = Coach(CATALOG, env={"OPENAI_API_KEY": "key"}, transport=transport)
        for stage in ("retry", "transfer"):
            self.assertEqual(coach.run(submission(stage, provider="openai"))["source"], "openai")
        retry, transfer = sent
        self.assertEqual(retry["context"]["prompt"], CATALOG["scenes"][0]["terms"][0]["challenge"])
        self.assertEqual(retry["history"][0]["answer"], FIRST)
        self.assertEqual(transfer["context"]["prompt"], CATALOG["scenes"][0]["transfer"])
        self.assertEqual(transfer["history"][1]["answer"], RETRY)

    def test_scene_prompts_include_situation_and_keep_word_as_a_focus(self):
        scene = CATALOG["scenes"][0]
        sent = []

        def transport(request):
            wire = json.loads(request.data)
            sent.append(json.loads(wire["messages"][1]["content"]))
            response = REMOTE if len(sent) == 1 else {
                "quote": "还有三份材料没收到", "feedback": "重讲增加了缺少材料的数量。",
                "previousQuote": "应该没什么风险",
            }
            return {"choices": [{"message": {"content": json.dumps(response)}}]}

        coach = Coach(CATALOG, env={"OPENAI_API_KEY": "key"}, transport=transport)
        for phase in ("first", "retry"):
            result = coach.run(submission(phase, task="scene", provider="openai"))
            self.assertEqual(result["source"], "openai")
        for body in sent:
            self.assertEqual(body["task"], "scene")
            for field in ("listener", "setting", "focus", "probe"):
                self.assertEqual(body["context"][field], scene[field])
            self.assertEqual(body["context"]["prompt"], scene["opening"])
            self.assertEqual(body["term"]["word"], scene["terms"][0]["word"])
            self.assertNotIn("challenge", body["term"])

    def test_provider_gets_the_actual_revision_and_transfer_prompts(self):
        scene = CATALOG["scenes"][0]
        previous = submission("transfer")["history"]
        previous[0]["next"] = "把截止前来不及补齐的材料说清楚。"
        previous[1]["next"] = "上午临时换会场，你会怎样说明缺项？"

        for stage, history, expected in (
            ("retry", previous[:1], "把截止前来不及补齐的材料说清楚。"),
            ("transfer", previous, "上午临时换会场，你会怎样说明缺项？"),
        ):
            with self.subTest(stage=stage):
                sent = []

                def transport(request):
                    sent.append(json.loads(request.data)["messages"])
                    response = {
                        "quote": "还有三份材料没收到", "feedback": "重讲增加了缺件数量。", "previousQuote": "应该没什么风险",
                    } if stage == "retry" else {
                        "quote": "还有两份材料没收到", "feedback": "你交代了缺件数。",
                        "example": "两份材料还缺着，我会在新会场标明缺项。", "comparison": "示范先交代缺件，再说行动。",
                    }
                    return {"choices": [{"message": {"content": json.dumps(response)}}]}

                coach = Coach(CATALOG, env={"OPENAI_API_KEY": "key"}, transport=transport)
                result = coach.run(submission(stage, task="scene", provider="openai", history=history))
                self.assertEqual(result["source"], "openai")
                data = json.loads(sent[0][1]["content"])
                self.assertEqual(data["history"][-1]["next"], expected)
                if stage == "retry":
                    self.assertEqual(data["context"]["prompt"], scene["opening"])
                    self.assertEqual(data["context"]["revision"], expected)
                else:
                    self.assertEqual(data["context"]["prompt"], expected)

    def test_natural_revision_directions_pass_and_vague_ones_fail(self):
        for mode, next_step, expected in (
            ("open", "开头把最可能影响交付的一项说具体。", "openai"),
            ("adaptive", "哪项材料最可能影响交付？把它补进这段汇报。", "openai"),
            ("open", "哪一项材料缺失最可能影响明天下午的交付？", "openai"),
            ("open", "表现不错，继续努力。", "local"),
            ("guided", "请重讲一遍。", "local"),
            ("open", CATALOG["scenes"][0]["transfer"], "local"),
        ):
            with self.subTest(mode=mode, next_step=next_step):
                response = {"choices": [{"message": {"content": json.dumps({**REMOTE, "next": next_step})}}]}
                coach = Coach(CATALOG, env={"OPENAI_API_KEY": "key"}, transport=lambda request: response)
                self.assertEqual(coach.run(submission(provider="openai", mode=mode))["source"], expected)


class HTTPServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.web = root / "web"
        self.web.mkdir()
        (self.web / "assets").mkdir()
        (self.web / "index.html").write_text("<h1>Expression Coach</h1>")
        (self.web / "assets" / "sample.svg").write_text("<svg/>")
        (self.web / "manifest.webmanifest").write_text("{}")
        (root / "secret.json").write_text('{"SECRET":"private"}')
        (self.web / "assets" / "link.json").symlink_to(root / "secret.json")
        self.httpd = make_server("127.0.0.1", 0, web_root=self.web, coach=Coach(CATALOG, env={}))
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.thread.join, 3)
        self.addCleanup(self.httpd.shutdown)
        self.address = f"http://127.0.0.1:{self.httpd.server_port}"

    def test_health_providers_home_and_asset(self):
        with urlopen(self.address + "/api/health") as response:
            self.assertEqual(json.load(response), {"ok": True})
        with urlopen(self.address + "/api/providers") as response:
            self.assertTrue(json.load(response)["providers"][0]["configured"])
        with urlopen(self.address + "/") as response:
            self.assertIn(b"Expression Coach", response.read())
        with urlopen(self.address + "/assets/sample.svg") as response:
            self.assertEqual(response.headers.get_content_type(), "image/svg+xml")
        with urlopen(self.address + "/manifest.webmanifest") as response:
            self.assertEqual(response.headers.get_content_type(), "application/manifest+json")

    def test_post_returns_an_evidence_anchored_result(self):
        request = Request(
            self.address + "/api/coach", method="POST",
            headers={"Content-Type": "application/json"},
            data=json.dumps(submission()).encode(),
        )
        with urlopen(request) as response:
            result = json.load(response)
            self.assertEqual(result["source"], "local")
            self.assertIn(result["quote"], FIRST)
            self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_rejects_cross_site_api_use(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port)
        self.addCleanup(connection.close)
        connection.request("POST", "/api/coach", json.dumps(submission()), {
            "Content-Type": "application/json", "Origin": "https://untrusted.example",
            "Sec-Fetch-Site": "cross-site",
        })
        response = connection.getresponse()
        self.assertEqual(response.status, 403)

    def test_rejects_paths_outside_web_root(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.httpd.server_port)
        self.addCleanup(connection.close)
        for path in ("/server.py", "/%2e%2e/secret.json", "/assets/link.json", "/assets/"):
            with self.subTest(path=path):
                connection.request("GET", path)
                response = connection.getresponse()
                self.assertEqual(response.status, 404)
                self.assertNotIn(b"private", response.read())
