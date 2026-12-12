"""Optional acceptance test. Start server.py first, then run with Playwright and Chrome."""
from pathlib import Path
from playwright.sync_api import expect, sync_playwright


def check():
    output = Path(__file__).resolve().parent / "screenshots"
    output.mkdir(exist_ok=True)
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 840})
        page.on("pageerror", lambda e: (errors.append(str(e)), print("page error", str(e))))
        page.on("console", lambda m: print(m.text[:240]) if m.type == "error" else None)
        page.goto("http://127.0.0.1:8136/")
        button = page.locator("#action")
        expect(button).to_contain_text("询问帕姆", timeout=30000)
        page.wait_for_timeout(1000)
        page.screenshot(path=output/"overview.png")
        page.locator("#study").click()
        expect(page.locator("#results tr")).to_have_count(3)
        page.locator("#protocol").select_option("course")
        expect(page.locator("#results tr").first).to_contain_text("3/5")
        page.locator("#apply").click()
        for i in range(3):
            page.locator("#tasks button").nth(i).click()
            for j in range(2 if i == 2 else 1):
                expect(button).to_contain_text("询问胡桃" if j else "询问帕姆",timeout=45000)
                button.click()
                expect(button).to_contain_text("步行前往")
                button.click()
            expect(button).to_contain_text("签到",timeout=75000)
            button.click()
            expect(button).to_have_attribute("data-done","true")
            print("T", i+1, page.locator("#metres").inner_text())
        page.locator("#reset").click()
        expect(button).to_contain_text("询问帕姆")
        page.locator("#overview").click()
        page.keyboard.down("w")
        page.wait_for_timeout(1000)
        page.keyboard.up("w")
        expect(page.locator("#metres")).not_to_have_text("步行 0 m")
        page.screenshot(path=output/"walk.png")
        page.locator("#study").click()
        page.locator("#demo").click()
        expect(button).to_contain_text("询问帕姆")
        button.click()
        expect(button).to_contain_text("科研工坊")
        page.locator("#notice").click()
        expect(button).to_contain_text("露台茶座")
        expect(page.locator("#speech")).to_contain_text("等一下")
        page.locator("#notice").click()
        expect(page.locator("#note")).to_contain_text("不会再次提醒")
        page.locator("#tasks button").first.click()
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("#reset").click()
        page.wait_for_timeout(500)
        page.screenshot(path=output/"mobile.png")
        browser.close()
    assert not errors, errors


if __name__ == "__main__":
    check()
