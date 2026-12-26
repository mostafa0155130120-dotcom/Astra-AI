"""Run against a disposable local frontend + API with no model key."""
from playwright.sync_api import sync_playwright
import os
import uuid

with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"),args=["--no-sandbox"])
    for width,height in [(1280,800),(390,844)]:
        page=browser.new_page(viewport={"width":width,"height":height},locale="en-US")
        page.set_default_timeout(12000)
        page.on("pageerror",lambda e:print("browser error",e))
        page.on("response",lambda r:print(r.status,r.url) if r.status>=400 else None)
        page.goto("http://127.0.0.1:3000")
        def button(name):
            return page.get_by_role("button",name=name,exact=True)
        button("Continue as guest").click()
        box=page.get_by_role("textbox",name="Message Astra")
        box.fill("add task read notes")
        box.press("Enter")
        page.get_by_text("Task created.",exact=False).wait_for()
        assert "astra_session" not in page.evaluate("document.cookie")
        button("عربي").click()
        assert page.locator("html").get_attribute("dir")=="rtl"
        box.fill("افتكر إن اسمي مصطفى")
        box.press("Enter")
        page.get_by_text("حفظت المعلومة",exact=False).wait_for()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if os.environ.get("SCREEN_DIR"):
            page.screenshot(path=os.environ["SCREEN_DIR"]+f"/screen{width}.png")
        page.locator("input[type=file]").set_input_files({"name":"notes.txt","mimeType":"text/plain","buffer":b"Astra test file with notes on neural networks."})
        box.fill("اشرح الملف")
        box.press("Enter")
        page.locator("footer [role=alert]").wait_for()
        assert any(x in page.locator("footer [role=alert]").inner_text() for x in ("مش متاح","failed"))
        if width<760:
            button("Menu").click()
        button("مساحة الضيف").click()
        button("احفظ المحادثات واعمل حساب").click()
        page.locator("input[type=email]").fill(uuid.uuid4().hex+"@example.com")
        page.locator("input[type=password]").fill(uuid.uuid4().hex)
        button("إنشاء الحساب").click()
        box.wait_for()
        box.fill("مهامي")
        box.press("Enter")
        page.locator(".assistant").filter(has_text="read notes").wait_for()
        print(width, "browser integration OK")
        page.close()
    browser.close()
