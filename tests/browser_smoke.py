"""Optional end-to-end check with a running app, Chromium and Python Playwright."""
import os
from playwright.sync_api import expect, sync_playwright

base = os.environ.get("COACH_TEST_URL", "http://127.0.0.1:3000")
with sync_playwright() as runner:
    browser = runner.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"),
                                     args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 1360, "height": 920})
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(base)
    expect(page.get_by_role("heading", name="场景探索", exact=True)).to_be_visible()
    cards = page.locator(".scene-card")
    expect(cards.first).to_be_visible()
    page.get_by_role("button", name="收藏：咖啡馆里的重逢", exact=True).click()
    page.get_by_role("link", name="我的收藏", exact=True).click()
    expect(cards).to_have_count(1)
    expect(cards.first).to_contain_text("咖啡馆里的重逢")
    page.reload()
    expect(cards).to_have_count(1)
    page.get_by_role("link", name="场景探索", exact=True).click()
    search = page.get_by_role("searchbox", name="搜索场景或词语")
    search.fill("寒暄")
    expect(cards.first).to_contain_text("咖啡馆里的重逢")
    search.fill("绝对没有的检索词")
    expect(cards).to_have_count(0)
    search.fill("")
    page.get_by_role("button", name="职场沟通", exact=True).click()
    expect(cards.first).to_contain_text("把进度说清楚")
    page.get_by_role("button", name="全部场景", exact=True).click()
    page.get_by_role("button", name="下一个精选场景").click()
    expect(page.locator(".feature-title")).not_to_have_text("初抵回声群岛")
    page.get_by_role("link", name="教练团队", exact=True).click()
    expect(page.get_by_text("沈老师", exact=True).last).to_be_visible()
    page.get_by_role("link", name="模型设置", exact=True).click()
    expect(page.get_by_text("DeepSeek", exact=False).first).to_be_visible()
    page.goto(base + "/#practice/coffee")
    expect(page.get_by_role("heading", name="咖啡馆里的重逢", exact=True)).to_be_visible()
    expect(page.get_by_role("radio", name="场景对话", exact=True)).to_be_checked()
    page.locator(".scene-object-viewer summary").click()
    model = page.locator(".scene-object-viewer canvas")
    expect(model).to_be_visible()
    before = model.evaluate("c => c.toDataURL()")
    page.get_by_role("button", name="向右旋转", exact=True).click()
    assert model.evaluate("c => c.toDataURL()") != before
    page.locator(".scene-object-viewer summary").click()
    page.get_by_text("辨词快局", exact=True).click()
    prompt = page.locator(".meaning-game blockquote")
    expect(prompt).to_contain_text("＿＿")
    page.locator(".meaning-options button").first.click()
    expect(prompt).not_to_contain_text("＿＿")
    expect(page.locator(".meaning-answer")).to_have_count(1)
    page.get_by_role("button", name="换一道题", exact=False).click()
    expect(prompt).to_contain_text("＿＿")
    for name in ("近况", "乔老师"):
        choice = page.get_by_role("radio", name=name, exact=True)
        choice.focus()
        page.keyboard.press("Space")
        expect(choice).to_be_checked()
    expect(page.get_by_role("radio", name="词语练习", exact=True)).to_be_checked()
    page.get_by_role("button", name="开始练习", exact=True).click()
    expect(page.locator(".coach-task-prompt")).to_contain_text("老队友")
    samples = [
        "刚考完一定累了。有空再说说你这阵子最开心的事。",
        "考完终于能歇歇了，有空时我想听听你的近况。",
        "好久不见，还记得我们一起做过的那份小组作业吗？",
    ]
    last_next = None
    for index, answer in enumerate(samples):
        page.get_by_role("textbox", name="你的表达").fill(answer)
        with page.expect_response(lambda r: r.url.endswith("/api/coach")) as captured:
            page.get_by_role("button", name="提交表达", exact=True).click()
        reply = captured.value
        result = reply.json()
        assert reply.ok and result["source"] == "local" and result["quote"] in answer
        sent = reply.request.post_data_json
        assert len(sent["history"]) == index and sent["teacherId"] == "qiao" and sent["task"] == "word"
        if last_next:
            assert sent["history"][-1]["next"] == last_next
        last_next = result["next"]
        if index < 2:
            label = ("开始重讲", "进入迁移")[index]
            page.get_by_role("button", name=label, exact=True).click()
            expect(page.locator(".coach-task-prompt")).to_have_text(result["next"])
    expect(page.get_by_role("heading", name="练习完成")).to_be_visible()
    page.get_by_role("button", name="保存并返回", exact=True).click()
    expect(page.get_by_role("heading", name="已保存的复盘")).to_be_visible()
    page.reload()
    page.locator(".record-details summary").click()
    for sample in samples:
        expect(page.get_by_text(sample, exact=True).first).to_be_visible()
    page.goto(base + "/#practice/coffee")
    page.get_by_role("button", name="开始练习", exact=True).click()
    expect(page.locator(".coach-task-prompt")).to_contain_text("小叶")
    page.set_viewport_size({"width": 390, "height": 844})
    for route in ("#explore", "#teachers", "#settings", "#practice/coffee"):
        page.goto(base + "/" + route)
        expect(page.locator("main h1").first).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), route
    assert not errors, errors
    browser.close()
print("Gallery, filters, bookmarks, teachers, model settings, 3D rotation, vocabulary game, three coaching turns, saved review, main scene and mobile layouts passed.")
