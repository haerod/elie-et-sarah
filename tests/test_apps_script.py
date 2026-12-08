"""Tests of apps-script/Code.gs, run in the browser against an in-memory spreadsheet
(tests/fake_apps_script.js) laid out like "Planification du mariage"."""
import copy
import json

import pytest

from conftest import ROOT
from test_rsvp_form import FULL_PAYLOAD

RSVP_HEADERS = [
    "Date RSVP", "Répondu par", "Téléphone", "Âge", "Brunch", "Tipi", "Places tipi",
    "Covoiturage", "Places covoit.", "Ville covoit.", "Garde d'enfants", "Chanson", "Message",
]
HEADERS = [
    "", "Prénom", "Nom", "Adresse mail", "Ville", "Invité par…", "Catégorie", "Tiers", "+1", "Invitation",
    "Réponse", "Enfants", "Nb d'invités", "Sera présent(e)", "Régime spécial", "Remarques",
    *RSVP_HEADERS, "Remerciements envoyés ?",
]
WRITTEN = {"Invitation", "Réponse", "Régime spécial", *RSVP_HEADERS}  # the only guest columns the script may write

GUESTS = [  # (first name, last name) from row 3
    ("Camille", "Martin"), ("Léo", "Martin"), ("Paul", "Martin"), ("Jean", "Dupont"), ("Jeanne", "Dupont"),
    ("Hélène", "Lefèvre"), ("Anne", "Petit"), ("Anne", "Petit"), ("Marc", "Sansliste"),
]
FIRST_ROW = 3
ROW = {f"{first} {last}": FIRST_ROW + i for i, (first, last) in enumerate(GUESTS)}


def col(header):
    return HEADERS.index(header)


# How each guest's "Invitation" cell is set up in the sheet: checkbox unless listed here.
INVITATION_RULES = {
    "Léo Martin": {"type": "VALUE_IN_LIST", "list": ["À envoyer", "Envoyée"], "showDropdown": True},
    "Paul Martin": {"type": "VALUE_IN_RANGE", "range": ["Listes", 1, 1, 2, 1]},  # À faire / Envoyé
    "Marc Sansliste": None,  # no checkbox nor dropdown
}


def initial_validations():
    rules = {}
    for name, row in ROW.items():
        rule = INVITATION_RULES.get(name, {"type": "CHECKBOX"})
        if rule:
            rules[f"{row},{col('Invitation') + 1}"] = rule
    return {"Liste des invités": rules}


def initial_sheets():
    block = [""] * len(HEADERS)
    block[col("Enfants")] = "DÉTAILS"
    block[col("Date RSVP")] = "RSVP"
    guests = []
    for first, last in GUESTS:
        row = [""] * len(HEADERS)
        row[col("Prénom")], row[col("Nom")] = first, last
        if f"{first} {last}" not in INVITATION_RULES:
            row[col("Invitation")] = False
        row[col("Ville")], row[col("Enfants")], row[col("Nb d'invités")] = "Paris", "1 enfant", 2
        row[col("Remarques")], row[col("Remerciements envoyés ?")] = f"note {first}", "Non"
        guests.append(row)
    return {
        "Liste des invités": [block, HEADERS, *guests],
        "Historique": [["Date", "Réponse brute"]],
        "Listes": [["À faire"], ["Envoyé"]],
        "À trier": [["Date", "Nom saisi", "Répondu par", "Présence", "Invité", "Valider", "Statut", "Données"]],
    }


class Script:
    def __init__(self, page):
        self.page = page

    def post(self, data):
        return self.page.evaluate("data => post(data)", data)

    def edit_to_sort(self, row, column, value):
        self.page.evaluate("([r, c, v]) => editToSort(r, c, v)", [row, column, value])

    def sheets(self):
        return self.page.evaluate("fake.dump()")

    def guest(self, name):
        """Cells of a guest row, by header."""
        cells = self.sheets()["Liste des invités"]["cells"][ROW[name] - 1]
        return {h: cells[i] if i < len(cells) else "" for i, h in enumerate(HEADERS) if h}

    def to_sort(self):
        return self.sheets()["À trier"]["cells"][1:]


@pytest.fixture(scope="module")
def page(browser):
    page = browser.new_page()
    page.add_script_tag(path=str(ROOT / "tests/fake_apps_script.js"))
    page.add_script_tag(content=(ROOT / "apps-script/Code.gs").read_text(encoding="utf-8"))
    yield page
    page.close()


@pytest.fixture
def script(page):
    page.evaluate("([sheets, rules]) => fake.reset(sheets, rules)", [initial_sheets(), initial_validations()])
    return Script(page)


def payload(**changes):
    data = copy.deepcopy(FULL_PAYLOAD)
    data.update(changes)
    return data


def assert_only_rsvp_columns_written(script):
    before = initial_sheets()["Liste des invités"]
    after = script.sheets()["Liste des invités"]["cells"]
    assert after[:2] == before[:2], "header rows changed"
    for row_before, row_after in zip(before[2:], after[2:]):
        for i, header in enumerate(HEADERS):
            if header not in WRITTEN:
                assert row_after[i] == row_before[i], f"column {header!r} changed"


# ---------- doPost ----------

def test_reply_from_the_form_fills_each_person_row(script):
    data = payload(name="camille  MARTIN", people=[
        {**FULL_PAYLOAD["people"][0], "name": "camille  MARTIN"},  # case and spaces
        {**FULL_PAYLOAD["people"][1], "name": "Martin Leo"},        # order and accent
        {**FULL_PAYLOAD["people"][2], "name": "Paul Martn"},        # small typo
    ])
    assert script.post(data) == {"ok": True}

    camille = script.guest("Camille Martin")
    assert isinstance(camille.pop("Date RSVP"), dict)
    assert {h: camille[h] for h in WRITTEN - {"Date RSVP"}} == {
        "Invitation": True, "Réponse": "Présent", "Régime spécial": "Végétarienne", "Répondu par": "camille  MARTIN",
        "Téléphone": "06 12 34 56 78", "Âge": "", "Brunch": "Oui", "Tipi": "Oui", "Places tipi": 2,
        "Covoiturage": "Propose des places", "Places covoit.": 3, "Ville covoit.": "Lyon",
        "Garde d'enfants": "Oui", "Chanson": "Le Freak - Chic", "Message": "À très vite !",
    }
    leo = script.guest("Léo Martin")
    assert (leo["Réponse"], leo["Âge"], leo["Brunch"], leo["Régime spécial"]) == ("Présent", 6, "Non", "")
    assert (leo["Tipi"], leo["Répondu par"], leo["Téléphone"]) == ("Oui", "camille  MARTIN", "06 12 34 56 78")
    paul = script.guest("Paul Martin")
    assert (paul["Réponse"], paul["Brunch"]) == ("Absent", "")
    # Invitation marked as sent whatever the cell is: checkbox, dropdown, dropdown from a range.
    assert [g["Invitation"] for g in (camille, leo, paul)] == [True, "Envoyée", "Envoyé"]
    # Tipi places count for the household: on the respondent's row only.
    assert [g["Places tipi"] for g in (camille, leo, paul)] == [2, "", ""]

    assert (script.guest("Jean Dupont")["Réponse"], script.guest("Jean Dupont")["Invitation"]) == ("", False)
    assert_only_rsvp_columns_written(script)
    assert script.to_sort() == []
    history = script.sheets()["Historique"]["cells"]
    assert len(history) == 2 and json.loads(history[1][1]) == data


def test_exact_form_payload_is_accepted(script):
    assert script.post(FULL_PAYLOAD) == {"ok": True}
    assert [script.guest(n)["Réponse"] for n in ["Camille Martin", "Léo Martin", "Paul Martin"]] == \
        ["Présent", "Présent", "Absent"]
    assert script.to_sort() == []


def test_new_reply_replaces_the_previous_one(script):
    script.post(FULL_PAYLOAD)
    later = payload(people=[{**FULL_PAYLOAD["people"][0], "attending": "non", "diet": "", "brunch": ""}],
                    childcare="", lodging="", places="", carpool="", carpoolSeats="", carpoolCity="", song="")
    assert script.post(later) == {"ok": True}
    camille = script.guest("Camille Martin")
    assert (camille["Réponse"], camille["Régime spécial"], camille["Tipi"], camille["Places tipi"]) == \
        ("Absent", "", "", "")
    assert len(script.sheets()["Historique"]["cells"]) == 3


def test_honeypot_drops_bots_silently(script):
    assert script.post(payload(website="http://spam.example")) == {"ok": True}
    assert script.sheets() == script.page.evaluate(
        "([sheets, rules]) => { fake.reset(sheets, rules); return fake.dump(); }",
        [initial_sheets(), initial_validations()])


@pytest.mark.parametrize("changes", [
    {"name": ""}, {"phone": ""}, {"people": []},
    {"people": [{**FULL_PAYLOAD["people"][0], "attending": ""}]},
])
def test_incomplete_reply_is_refused(script, changes):
    assert script.post(payload(**changes)) == {"ok": False, "error": "missing name, phone or attendance"}
    assert len(script.sheets()["Historique"]["cells"]) == 1


def test_malformed_body_is_refused(script):
    answer = script.post("not json")
    assert answer["ok"] is False and "SyntaxError" in answer["error"]


def test_unknown_answer_code_is_refused(script):
    data = payload(people=[{**FULL_PAYLOAD["people"][0], "attending": "peut-etre"}])
    assert script.post(data) == {"ok": False, "error": "Error: unknown value: peut-etre"}


@pytest.mark.parametrize("options, sent", [
    (["À envoyer", "Envoyée"], "Envoyée"),
    (["Non envoyée", "Envoyé"], "Envoyé"),
    (["Pas envoyée", "Envoyées"], "Envoyées"),
    (["à envoyer", "envoye"], "envoye"),
    (["À envoyer", "Non envoyée"], None),
])
def test_invitation_dropdown_takes_the_sent_option(script, options, sent):
    cell = f"{ROW['Léo Martin']},{col('Invitation') + 1}"
    script.page.evaluate("([cell, list]) => { fake.sheets['Liste des invités'].validations[cell] ="
                         " { type: 'VALUE_IN_LIST', list, showDropdown: true }; }", [cell, options])
    answer = script.post(FULL_PAYLOAD)
    if sent:
        assert answer == {"ok": True}
        assert script.guest("Léo Martin")["Invitation"] == sent
    else:
        assert answer["ok"] is False and 'no "sent" value for the Invitation cell' in answer["error"]


def test_invitation_cell_without_sent_value_is_refused(script):
    data = payload(name="Marc Sansliste", people=[{**FULL_PAYLOAD["people"][0], "name": "Marc Sansliste"}])
    answer = script.post(data)
    assert answer["ok"] is False
    assert 'no "sent" value for the Invitation cell' in answer["error"]


def test_free_text_cannot_become_a_formula(script):
    data = payload(phone="+33 6 12 34 56 78", song='=HYPERLINK("http://x")', message="@moi", carpoolCity="-",
                   people=[{**FULL_PAYLOAD["people"][0], "diet": "=1+1"}])
    script.post(data)
    camille = script.guest("Camille Martin")
    assert (camille["Téléphone"], camille["Chanson"], camille["Message"], camille["Ville covoit."],
            camille["Régime spécial"]) == ("'+33 6 12 34 56 78", "'=HYPERLINK(\"http://x\")", "'@moi", "'-", "'=1+1")


# ---------- "À trier" ----------

def test_unknown_companion_goes_to_sort(script):
    zoe = {"name": "Zoé Inconnue", "age": "4", "attending": "oui", "diet": "", "brunch": "oui"}
    data = payload(people=[FULL_PAYLOAD["people"][0], zoe])
    assert script.post(data) == {"ok": True}
    assert script.guest("Camille Martin")["Réponse"] == "Présent"

    [row] = script.to_sort()
    assert isinstance(row[0], dict)
    assert row[1:7] == ["Zoé Inconnue", "Camille Martin", "Présent", "", False, ""]
    stored = json.loads(row[7])
    assert stored["person"] == zoe and stored["group"] == data
    sheet = script.sheets()["À trier"]
    assert sheet["checkboxes"] == ["2,6"]
    rule = sheet["validations"]["2,5"]
    assert rule["allowInvalid"] is False and rule["showDropdown"] is True
    assert sorted(rule["list"]) == sorted(set(ROW))  # every guest once, duplicates merged


@pytest.mark.parametrize("name", [
    "Anne Petit",    # two guests with this exact name
    "Jeann Dupont",  # as close to Jean Dupont as to Jeanne Dupont
    "Camille",       # too far from any full name
])
def test_unsure_match_goes_to_sort(script, name):
    script.post(payload(name=name, people=[{**FULL_PAYLOAD["people"][0], "name": name}]))
    assert [r[1] for r in script.to_sort()] == [name]
    assert all(script.guest(g)["Réponse"] == "" for g in ROW)


def test_closest_names_come_first_in_the_dropdown(script):
    script.post(payload(name="Jeann Dupont", people=[{**FULL_PAYLOAD["people"][0], "name": "Jeann Dupont"}]))
    rule = script.sheets()["À trier"]["validations"]["2,5"]
    assert set(rule["list"][:2]) == {"Jean Dupont", "Jeanne Dupont"}


def test_same_guest_twice_in_one_reply(script):
    person = {**FULL_PAYLOAD["people"][0], "name": "Jean Dupont"}
    script.post(payload(name="Jean Dupont", people=[person, {**person, "name": "jean dupont", "attending": "non"}]))
    assert script.guest("Jean Dupont")["Réponse"] == "Présent"
    assert [r[1] for r in script.to_sort()] == ["jean dupont"]


def test_validate_fills_the_chosen_guest(script):
    zoe = {"name": "Helene", "age": "", "attending": "incertain", "diet": "Vegan", "brunch": "incertain"}
    script.post(payload(people=[FULL_PAYLOAD["people"][0], zoe]))
    script.edit_to_sort(2, 5, "Hélène Lefèvre")
    assert script.guest("Hélène Lefèvre")["Réponse"] == ""  # choosing alone does nothing
    script.edit_to_sort(2, 6, True)

    helene = script.guest("Hélène Lefèvre")
    assert (helene["Réponse"], helene["Régime spécial"], helene["Brunch"], helene["Répondu par"], helene["Tipi"]) == \
        ("Peut-être", "Vegan", "Ne sait pas", "Camille Martin", "Oui")
    assert isinstance(helene["Date RSVP"], dict)
    assert (helene["Invitation"], helene["Places tipi"]) == (True, "")  # a companion: no tipi places
    row = script.to_sort()[0]
    assert row[5] is True
    assert row[6] == f"Rattaché à la ligne {ROW['Hélène Lefèvre']} le dd.MM.yyyy HH:mm@Europe/Paris"
    assert_only_rsvp_columns_written(script)


def test_validated_respondent_gets_the_tipi_places(script):
    script.post(payload(name="Camile", people=[{**FULL_PAYLOAD["people"][0], "name": "Camile"}]))
    script.edit_to_sort(2, 5, "Camille Martin")
    script.edit_to_sort(2, 6, True)
    camille = script.guest("Camille Martin")
    assert (camille["Réponse"], camille["Places tipi"], camille["Invitation"]) == ("Présent", 2, True)


@pytest.mark.parametrize("guest, message", [
    ("", "Choisir un invité dans la colonne « Invité », puis recocher « Valider »."),
    ("Anne Petit", "Plusieurs invités portent ce nom : remplir leur ligne à la main."),
    ("Personne Inconnue", "Invité introuvable dans la liste des invités."),
])
def test_validate_refusals(script, guest, message):
    script.post(payload(people=[FULL_PAYLOAD["people"][0], {**FULL_PAYLOAD["people"][1], "name": "Zoé Inconnue"}]))
    if guest:
        script.edit_to_sort(2, 5, guest)
    script.edit_to_sort(2, 6, True)
    row = script.to_sort()[0]
    assert (row[5], row[6]) == (False, message)
    assert script.guest("Anne Petit")["Réponse"] == ""


def test_unticking_or_other_cells_do_nothing(script):
    script.post(payload(people=[FULL_PAYLOAD["people"][0], {**FULL_PAYLOAD["people"][1], "name": "Zoé Inconnue"}]))
    before = script.sheets()["Liste des invités"]
    script.edit_to_sort(2, 5, "Hélène Lefèvre")
    script.edit_to_sort(2, 6, False)
    script.edit_to_sort(2, 7, True)
    assert script.sheets()["Liste des invités"] == before
