"""Walk the formal baseline, a cognitive game and a two-item assessment in Chromium."""
import os
from playwright.sync_api import expect, sync_playwright

with sync_playwright() as engine:
    with engine.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"), args=["--no-sandbox"]) as browser:
        page = browser.new_page()
        errors, posts = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: posts.append(request.post_data_json) if request.url.endswith("/api/coach") else None)
        page.goto(os.environ.get("COACH_TEST_URL", "http://localhost:3000") + "/#course")
        action = lambda name: page.locator('[data-course-action="' + name + '"]')
        for entry, expected in (("baseline", 3), ("game", 0), ("review", 2)):
            posts.clear()
            if entry == "game":
                page.locator('[data-tab="games"]').click()
                assert page.locator("[data-game]").count() == 12
                page.locator('[data-game="G03"]').click()
            else:
                action(entry).click()
            for _ in range(35):
                if action("save").is_visible():
                    break
                if action("next").is_visible():
                    action("next").click()
                else:
                    if entry == "review" and len(posts) == 0:
                        expect(page.locator(".course-feedback")).to_have_count(0)
                    page.locator('#course-answer').fill("目前已核对八份材料，能否如期补齐还需向对接人确认。")
                    page.locator('[data-course-form="answer"] button[type="submit"]').click()
                    expect(page.locator('[data-course-form] button[disabled]')).to_have_count(0)
            expect(action("save")).to_be_visible()
            assert len(posts) == expected, (entry, len(posts))
            action("leave").click()
        assert not errors, errors
print("Formal course baseline, contextual game and paired review passed.")
