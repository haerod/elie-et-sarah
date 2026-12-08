"""Browser tests of the RSVP form (index.html + js/main.js).

The Apps Script endpoint is intercepted: each test sees the exact request the form sends
and chooses the answer. Every other outside request (Google Fonts...) is blocked.
"""
import json
import re

import pytest
from playwright.sync_api import expect

from conftest import ROOT

ENDPOINT = re.search(r'const RSVP_ENDPOINT = "([^"]+)"', (ROOT / "js/main.js").read_text(encoding="utf-8")).group(1)


class Site:
    """The page plus the intercepted RSVP requests."""

    def __init__(self, page):
        self.page = page
        self.requests = []      # requests sent to the endpoint
        self.reply = {"ok": True}
        self.fail_network = False
        self.hold = False       # keep the request pending until release()
        self.held = None
        self.errors = []
        page.on("pageerror", lambda err: self.errors.append(str(err)))
        page.route("**/*", self._route)

    def _route(self, route):
        url = route.request.url
        if url.startswith(ENDPOINT):
            self.requests.append(route.request)
            if self.hold:
                self.held = route
            elif self.fail_network:
                route.abort()
            else:
                route.fulfill(status=200, content_type="application/json", body=json.dumps(self.reply))
        elif url.startswith("http://127.0.0.1"):
            route.continue_()
        else:
            route.abort()

    def release(self):
        self.held.fulfill(status=200, content_type="application/json", body=json.dumps(self.reply))

    # ---- form helpers ----

    @property
    def form(self):
        return self.page.locator("#rsvp-form")

    def field(self, name):
        return self.form.locator(f"[name={name}]")

    def radio(self, name, value):
        return self.form.locator(f"input[name={name}][value={value}]")

    def fill(self, name, value):
        self.field(name).fill(value)

    def choose(self, name, value):
        self.radio(name, value).check()

    def add_guest(self, name, attending=None, age=None, diet=None, brunch=None):
        rows = self.form.locator(".guest-row")
        index = rows.count()
        self.form.locator(".add-guest").click()
        row = rows.nth(index)
        row.locator(".g-name").fill(name)
        if age is not None:
            row.locator(".g-age").fill(age)
        if attending:
            row.locator(f".g-attending[value={attending}]").check()
        if diet is not None:
            row.locator(".g-diet").fill(diet)
        if brunch:
            row.locator(f".g-brunch[value={brunch}]").check()
        return row

    def submit(self):
        self.form.locator("button[type=submit]").click()

    def status(self):
        return self.form.locator(".form-status")

    def tr(self, key):
        return self.page.evaluate("key => TRANSLATIONS[document.documentElement.lang][key]", key)

    def payload(self, index=-1):
        return json.loads(self.requests[index].post_data)

    def basics(self, attending="oui"):
        self.fill("name", "Camille Martin")
        self.fill("phone", "06 12 34 56 78")
        self.choose("attending", attending)


def open_site(browser, base_url, lang="fr", now=None, **context_args):
    """now: ISO date the page sees as the current time (default: the real one)."""
    context = browser.new_context(**context_args)
    context.add_init_script(f"localStorage.setItem('lang', '{lang}')")
    page = context.new_page()
    if now:
        page.clock.set_fixed_time(now)
    site = Site(page)
    page.goto(base_url)
    page.locator("#rsvp").scroll_into_view_if_needed()
    return site


@pytest.fixture
def site(browser, base_url):
    site = open_site(browser, base_url)
    yield site
    assert site.errors == [], f"JavaScript errors: {site.errors}"
    site.page.context.close()


def expect_rejected(site, key, invalid):
    """The form refused to send: right message, faulty field outlined and focused, nothing sent."""
    expect(site.status()).to_have_text(site.tr(key))
    expect(site.status()).to_have_attribute("data-kind", "error")
    expect(invalid).to_have_class(re.compile(r"\binvalid\b"))
    assert invalid.evaluate("el => el === document.activeElement || el.contains(document.activeElement)")
    assert site.form.locator(".invalid").count() == 1
    assert site.requests == []


# ---------- Validation ----------

def test_empty_form_points_to_name(site):
    site.submit()
    expect_rejected(site, "rsvp.invalid", site.field("name"))


def test_missing_phone(site):
    site.fill("name", "Camille Martin")
    site.submit()
    expect_rejected(site, "rsvp.invalid", site.field("phone"))


def test_missing_attendance(site):
    site.fill("name", "Camille Martin")
    site.fill("phone", "0612345678")
    site.submit()
    expect_rejected(site, "rsvp.invalid", site.radio("attending", "oui").locator("xpath=ancestor::fieldset"))


def test_blank_spaces_do_not_count_as_a_name(site):
    site.fill("name", "   ")
    site.fill("phone", "0612345678")
    site.choose("attending", "oui")
    site.submit()
    expect_rejected(site, "rsvp.invalid", site.field("name"))


def test_outline_clears_when_the_guest_types(site):
    site.submit()
    expect(site.field("name")).to_have_class(re.compile("invalid"))
    site.field("name").type("C")
    expect(site.field("name")).not_to_have_class(re.compile("invalid"))


def test_companion_without_attendance(site):
    site.basics()
    row = site.add_guest("Léo Martin")
    site.submit()
    expect_rejected(site, "rsvp.invalidGuests", row.locator("fieldset:has(.g-attending)"))


@pytest.mark.parametrize("age", ["18", "-1", "2.5"])
def test_child_age_out_of_range(site, age):
    site.basics()
    row = site.add_guest("Léo Martin", attending="oui", age=age)
    site.submit()
    expect_rejected(site, "rsvp.invalidAge", row.locator(".g-age"))


@pytest.mark.parametrize("places", ["", "0", "3"])
def test_tipi_places_out_of_range(site, places):
    site.basics()
    site.add_guest("Léo Martin", attending="oui")
    site.choose("lodging", "tipi")
    expect(site.field("places")).to_be_visible()
    site.fill("places", places)
    site.submit()
    expect_rejected(site, "rsvp.invalidPlaces", site.field("places"))


@pytest.mark.parametrize("seats", ["", "0", "9"])
def test_carpool_seats_out_of_range(site, seats):
    site.basics()
    site.choose("carpool", "propose")
    site.fill("carpoolSeats", seats)
    site.submit()
    expect_rejected(site, "rsvp.invalidSeats", site.field("carpoolSeats"))


# ---------- Questions shown or hidden ----------

def test_questions_follow_the_answers(site):
    form = site.form
    for selector in ["[name=diet]", ".guests", ".if-group", "[name=message]"]:
        expect(form.locator(selector)).to_be_hidden()

    site.choose("attending", "non")
    expect(form.locator(".guests")).to_be_visible()
    expect(site.field("message")).to_be_visible()
    expect(site.field("diet")).to_be_hidden()
    expect(form.locator(".if-group")).to_be_hidden()

    site.choose("attending", "oui")
    expect(site.field("diet")).to_be_visible()
    expect(form.locator(".if-group")).to_be_visible()
    expect(form.locator(".if-children")).to_be_hidden()
    expect(site.field("places")).to_be_hidden()

    # Every tipi request asks how many places, for at most the people attending.
    site.choose("lodging", "tipi")
    expect(site.field("places")).to_be_visible()
    expect(site.field("places")).to_have_attribute("max", "1")
    site.choose("lodging", "autre")
    expect(site.field("places")).to_be_hidden()
    site.choose("lodging", "tipi")

    row = site.add_guest("Léo Martin")
    expect(row.locator(".g-diet")).to_be_hidden()
    row.locator(".g-attending[value=oui]").check()
    expect(row.locator(".g-diet")).to_be_visible()
    expect(site.field("places")).to_be_visible()
    expect(site.field("places")).to_have_attribute("max", "2")

    # Childcare is asked once an attending companion has an age.
    row.locator(".g-age").fill("6")
    expect(form.locator(".if-children")).to_be_visible()
    row.locator(".g-attending[value=non]").check()
    expect(form.locator(".if-children")).to_be_hidden()

    site.choose("carpool", "besoin")
    expect(site.field("carpoolCity")).to_be_visible()
    expect(site.field("carpoolSeats")).to_be_hidden()
    site.choose("carpool", "propose")
    expect(site.field("carpoolSeats")).to_be_visible()
    site.choose("carpool", "non")
    expect(site.field("carpoolCity")).to_be_hidden()

    row.locator(".remove-guest").click()
    expect(form.locator(".guest-row")).to_have_count(0)


def test_each_companion_has_its_own_radio_group(site):
    site.basics()
    first = site.add_guest("Léo Martin", attending="oui")
    second = site.add_guest("Paul Martin", attending="non")
    expect(first.locator(".g-attending[value=oui]")).to_be_checked()
    expect(second.locator(".g-attending[value=non]")).to_be_checked()
    expect(site.radio("attending", "oui")).to_be_checked()


def test_honeypot_is_off_screen(site):
    box = site.field("website").bounding_box()
    assert box["x"] + box["width"] < 0
    assert site.field("website").get_attribute("tabindex") == "-1"


def test_sticky_button_hides_on_the_rsvp_section(site):
    sticky = site.page.locator(".btn-sticky").first
    site.page.evaluate("window.scrollTo(0, 0)")
    expect(sticky).not_to_have_class(re.compile("is-hidden"))
    site.page.locator("#rsvp-form button[type=submit]").scroll_into_view_if_needed()
    expect(sticky).to_have_class(re.compile("is-hidden"))


@pytest.mark.parametrize("now, photos, form_shown", [
    ("2027-10-12T23:59:00+02:00", False, True),
    ("2027-10-13T00:00:00+02:00", True, True),
    ("2027-10-17T23:59:00+02:00", True, True),
    ("2027-10-18T00:00:00+02:00", True, False),
])
def test_dates_switch_the_sticky_button_and_the_form(browser, base_url, now, photos, form_shown):
    site = open_site(browser, base_url, now=now)
    try:
        page = site.page
        page.evaluate("window.scrollTo(0, 0)")
        rsvp_button, photos_button = page.locator(".btn-sticky").all()
        shown, hidden = (photos_button, rsvp_button) if photos else (rsvp_button, photos_button)
        expect(shown).to_be_visible()
        expect(hidden).to_be_hidden()
        expect(site.form).to_be_visible() if form_shown else expect(site.form).to_be_hidden()
        expect(page.locator("#photos")).to_be_visible()
        if photos:
            expect(photos_button).to_have_attribute("href", re.compile("drive.google.com"))
            expect(photos_button).to_have_text(site.tr("photos.title"))
            page.locator("#photos .btn").scroll_into_view_if_needed()
            expect(photos_button).to_have_class(re.compile("is-hidden"))
        assert site.errors == []
    finally:
        site.page.context.close()


# ---------- Sending ----------

FULL_PAYLOAD = {
    "lang": "fr",
    "website": "",
    "name": "Camille Martin",
    "phone": "06 12 34 56 78",
    "people": [
        {"name": "Camille Martin", "age": "", "attending": "oui", "diet": "Végétarienne", "brunch": "oui"},
        {"name": "Léo Martin", "age": "6", "attending": "oui", "diet": "", "brunch": "non"},
        {"name": "Paul Martin", "age": "", "attending": "non", "diet": "", "brunch": ""},
    ],
    "childcare": "oui",
    "lodging": "tipi",
    "places": "2",
    "carpool": "propose",
    "carpoolSeats": "3",
    "carpoolCity": "Lyon",
    "song": "Le Freak - Chic",
    "message": "À très vite !",
}


def fill_full_form(site):
    site.basics()
    site.fill("diet", "  Végétarienne  ")
    site.choose("brunch", "oui")
    site.add_guest("Léo Martin", attending="oui", age="6", brunch="non")
    # Answered for Paul then changed: his hidden diet and brunch must not be sent.
    site.add_guest("Paul Martin", attending="oui", diet="Sans gluten", brunch="oui")
    site.form.locator(".guest-row").nth(1).locator(".g-attending[value=non]").check()
    removed = site.add_guest("Personne Retirée", attending="oui")
    removed.locator(".remove-guest").click()
    site.form.locator(".add-guest").click()  # empty row: ignored
    site.choose("childcare", "oui")
    site.choose("lodging", "tipi")
    site.fill("places", "2")
    site.choose("carpool", "propose")
    site.fill("carpoolSeats", "3")
    site.fill("carpoolCity", "Lyon")
    site.fill("song", "Le Freak - Chic")
    site.fill("message", "À très vite !")


def test_full_reply_is_sent_and_thanked(site):
    fill_full_form(site)
    site.submit()

    done = site.page.locator("#rsvp-done")
    expect(done).to_be_visible()
    expect(done).to_contain_text(site.tr("rsvp.success"))
    expect(site.form).to_be_hidden()

    assert len(site.requests) == 1
    request = site.requests[0]
    assert request.method == "POST"
    assert request.url == ENDPOINT
    assert request.headers["content-type"] == "text/plain;charset=utf-8"
    assert site.payload() == FULL_PAYLOAD

    # The form is emptied, and comes back for another reply.
    done.locator("button").click()
    expect(site.form).to_be_visible()
    expect(done).to_be_hidden()
    expect(site.field("name")).to_have_value("")
    expect(site.radio("attending", "oui")).not_to_be_checked()
    expect(site.form.locator(".guest-row")).to_have_count(0)
    expect(site.form.locator(".if-group")).to_be_hidden()
    expect(site.status()).to_have_text("")


@pytest.mark.parametrize("places", ["", "2"])
def test_single_tipi_request_needs_one_place(site, places):
    site.basics()
    site.choose("lodging", "tipi")
    site.fill("places", places)
    site.submit()
    expect_rejected(site, "rsvp.invalidPlaces", site.field("places"))


def test_single_tipi_request_is_sent(site):
    site.basics()
    site.choose("lodging", "tipi")
    site.fill("places", "1")
    site.submit()
    expect(site.page.locator("#rsvp-done")).to_be_visible()
    assert site.payload()["places"] == "1"


def test_hidden_answers_are_not_sent(site):
    site.basics()
    site.fill("diet", "Végétarienne")
    site.choose("brunch", "oui")
    site.choose("lodging", "tipi")
    site.choose("carpool", "propose")
    site.fill("carpoolSeats", "3")
    site.choose("carpool", "besoin")
    site.fill("carpoolCity", "Lyon")
    site.fill("song", "Une chanson")
    site.choose("attending", "non")
    site.fill("message", "Désolée !")
    site.submit()
    expect(site.page.locator("#rsvp-done")).to_be_visible()
    assert site.payload() == {
        "lang": "fr", "website": "", "name": "Camille Martin", "phone": "06 12 34 56 78",
        "people": [{"name": "Camille Martin", "age": "", "attending": "non", "diet": "", "brunch": ""}],
        "childcare": "", "lodging": "", "places": "", "carpool": "", "carpoolSeats": "",
        "carpoolCity": "", "song": "", "message": "Désolée !",
    }


def test_carpool_seats_dropped_when_looking_for_a_seat(site):
    site.basics()
    site.choose("carpool", "propose")
    site.fill("carpoolSeats", "3")
    site.choose("carpool", "besoin")
    site.fill("carpoolCity", "Lyon")
    site.submit()
    expect(site.page.locator("#rsvp-done")).to_be_visible()
    payload = site.payload()
    assert (payload["carpool"], payload["carpoolSeats"], payload["carpoolCity"]) == ("besoin", "", "Lyon")


def test_button_disabled_while_sending(site):
    site.hold = True
    site.basics()
    site.submit()
    expect(site.status()).to_have_text(site.tr("rsvp.sending"))
    expect(site.form.locator("button[type=submit]")).to_be_disabled()
    site.release()
    expect(site.page.locator("#rsvp-done")).to_be_visible()
    expect(site.form.locator("button[type=submit]")).to_be_enabled()


def test_server_refusal_keeps_the_answers(site):
    site.reply = {"ok": False, "error": "unknown value: x"}
    site.basics()
    site.fill("message", "Coucou")
    site.submit()
    expect(site.status()).to_have_text(site.tr("rsvp.error"))
    expect(site.status()).to_have_attribute("data-kind", "error")
    expect(site.page.locator("#rsvp-done")).to_be_hidden()
    expect(site.field("message")).to_have_value("Coucou")
    expect(site.form.locator("button[type=submit]")).to_be_enabled()

    # A second try goes through.
    site.reply = {"ok": True}
    site.submit()
    expect(site.page.locator("#rsvp-done")).to_be_visible()
    assert len(site.requests) == 2
    site.errors.clear()  # the failed try is logged with console.error, not a page error


def test_network_failure(site):
    site.fail_network = True
    site.basics()
    site.submit()
    expect(site.status()).to_have_text(site.tr("rsvp.error"))
    expect(site.form).to_be_visible()
    expect(site.form.locator("button[type=submit]")).to_be_enabled()


# ---------- English and mobile ----------

def test_english(site):
    site.page.locator("[data-lang=en]").first.click()
    site.submit()
    expect(site.status()).to_have_text(site.page.evaluate("TRANSLATIONS.en['rsvp.invalid']"))
    site.basics()
    site.submit()
    expect(site.page.locator("#rsvp-done")).to_contain_text(site.page.evaluate("TRANSLATIONS.en['rsvp.success']"))
    assert site.payload()["lang"] == "en"


def test_mobile(browser, base_url):
    site = open_site(browser, base_url, lang="en", viewport={"width": 390, "height": 844},
                     is_mobile=True, has_touch=True)
    try:
        page = site.page
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        fill_full_form(site)
        assert site.form.evaluate("f => f.scrollWidth <= f.clientWidth")
        site.submit()
        expect(page.locator("#rsvp-done")).to_be_in_viewport()
        assert site.payload() == {**FULL_PAYLOAD, "lang": "en"}
        assert site.errors == []
    finally:
        site.page.context.close()
