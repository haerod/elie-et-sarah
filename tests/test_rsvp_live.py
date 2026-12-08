"""Checks of the deployed Apps Script web app, from the local site, as a browser would call it.
Run with --live. Both requests are refused or dropped by doPost before anything is written."""
import pytest

from test_rsvp_form import ENDPOINT, FULL_PAYLOAD

pytestmark = pytest.mark.live

SEND = """async ([url, data]) => {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "text/plain;charset=utf-8" },
    body: JSON.stringify(data),
  });
  return response.json();
}"""


@pytest.fixture
def page(browser, base_url):
    page = browser.new_page()
    page.goto(base_url)
    yield page
    page.close()


def test_endpoint_runs_the_current_validation(page):
    answer = page.evaluate(SEND, [ENDPOINT, {**FULL_PAYLOAD, "phone": ""}])
    assert answer == {"ok": False, "error": "missing name, phone or attendance"}


def test_endpoint_accepts_a_reply_without_writing_it(page):
    # The honeypot is filled: the script answers like for a real reply but drops it.
    answer = page.evaluate(SEND, [ENDPOINT, {**FULL_PAYLOAD, "website": "test automatique"}])
    assert answer == {"ok": True}
