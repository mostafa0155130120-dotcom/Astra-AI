from app.main import _is_interactive_browser_request


def test_interactive_browser_requests_are_detected():
    assert _is_interactive_browser_request("Open the site and click Continue")
    assert _is_interactive_browser_request("افتح الموقع واضغط على زر التسجيل")


def test_read_only_page_summaries_are_not_treated_as_interactive_actions():
    assert not _is_interactive_browser_request("Summarize https://example.com")
    assert not _is_interactive_browser_request("اقرأ الرابط ولخص الصفحة")

