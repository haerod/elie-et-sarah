// Google Apps Script bound to the "Planification du mariage" spreadsheet.
//
// doPost receives the RSVP form as JSON (see collectRsvp in js/main.js), keeps the raw
// submission in "Historique", then fills each person's row in "Liste des invités",
// found by approximate name match. People not matched with confidence go to "À trier",
// where the couple picks the guest in a dropdown and ticks "Valider" (onValidate).
//
// Run setup() once from the editor: it adds the RSVP columns, the two tabs and the trigger.

const GUESTS_SHEET = "Liste des invités";
const HISTORY_SHEET = "Historique";
const TO_SORT_SHEET = "À trier";

const HEADER_ROW = 2;
const FIRST_GUEST_ROW = 3;

// Existing columns, found by their header in row 2.
const COL = {
  firstName: "Prénom",
  lastName: "Nom",
  invitation: "Invitation", // marked as sent once the guest answers (checkbox or dropdown)
  attending: "Réponse",     // dropdown: Présent / Absent / Peut-être
  diet: "Régime spécial",
  notes: "Remarques",       // the RSVP columns are inserted right after this one
  detailsBlock: "Enfants",  // first column of the "DÉTAILS" block, whose style the "RSVP" block copies
};

// New columns, under a merged "RSVP" header block.
const RSVP_HEADERS = [
  "Date RSVP", "Répondu par", "Téléphone", "Âge", "Brunch", "Tipi", "Places tipi",
  "Covoiturage", "Places covoit.", "Ville covoit.", "Garde d'enfants", "Chanson", "Message",
];

const HISTORY_HEADERS = ["Date", "Réponse brute"];
const TO_SORT_HEADERS = ["Date", "Nom saisi", "Répondu par", "Présence", "Invité", "Valider", "Statut", "Données"];
const TO_SORT_GUEST_COL = 5;
const TO_SORT_VALIDATE_COL = 6;
const TO_SORT_STATUS_COL = 7;
const TO_SORT_DATA_COL = 8;

// Form codes -> sheet labels. An unknown code throws.
const ATTENDANCE = { oui: "Présent", non: "Absent", incertain: "Peut-être" };
const YES_NO = { oui: "Oui", non: "Non", "": "" };
const BRUNCH = { oui: "Oui", non: "Non", incertain: "Ne sait pas", "": "" };
const LODGING = { tipi: "Oui", autre: "Non", incertain: "Ne sait pas", "": "" };
const CARPOOL = { besoin: "Cherche une place", propose: "Propose des places", non: "Non", incertain: "Ne sait pas", "": "" };

// A name is matched when it is exact, or when its similarity (0..1) reaches MIN_SCORE
// and beats the next guest by at least MIN_MARGIN (see isConfident).
const MIN_SCORE = 0.85;
const MIN_MARGIN = 0.1;

// ---------- Web app ----------

function doPost(e) {
  try {
    const data = JSON.parse(e.postData.contents);

    // Honeypot filled: silently drop bot submissions.
    if (data.website) return json({ ok: true });

    if (!data.name || !data.phone || !data.people || !data.people.length || !data.people[0].attending) {
      return json({ ok: false, error: "missing name, phone or attendance" });
    }
    withLock(() => recordRsvp(data));
    return json({ ok: true });
  } catch (err) {
    return json({ ok: false, error: String(err) });
  }
}

function recordRsvp(data) {
  const date = new Date();
  sheetByName(HISTORY_SHEET).appendRow([date, JSON.stringify(data)]);

  const guestSheet = sheetByName(GUESTS_SHEET);
  const cols = guestColumns(guestSheet);
  const guests = readGuests(guestSheet, cols);
  const usedRows = new Set();
  data.people.forEach((person, i) => {
    const isRespondent = i === 0; // the form puts the respondent first
    const ranked = rankGuests(guests, person.name);
    const [best, second] = ranked;
    if (isConfident(best, second) && !usedRows.has(best.guest.row)) {
      usedRows.add(best.guest.row);
      writeAnswer(guestSheet, cols, best.guest.row, person, data, date, isRespondent);
    } else {
      addToSort(ranked, person, data, date, isRespondent);
    }
  });
}

// ---------- "À trier" validation (installable onEdit trigger, created by setup) ----------

function onValidate(e) {
  const range = e.range;
  const sheet = range.getSheet();
  if (sheet.getName() !== TO_SORT_SHEET || range.getColumn() !== TO_SORT_VALIDATE_COL
      || range.getNumRows() !== 1 || range.getNumColumns() !== 1 || range.getRow() <= 1
      || range.getValue() !== true) return;

  withLock(() => {
    const row = range.getRow();
    const values = sheet.getRange(row, 1, 1, TO_SORT_HEADERS.length).getValues()[0];
    const guestLabel = String(values[TO_SORT_GUEST_COL - 1]);
    const status = sheet.getRange(row, TO_SORT_STATUS_COL);
    const refuse = message => { range.setValue(false); status.setValue(message); };

    if (!guestLabel) return refuse("Choisir un invité dans la colonne « Invité », puis recocher « Valider ».");
    const guestSheet = sheetByName(GUESTS_SHEET);
    const cols = guestColumns(guestSheet);
    const matches = readGuests(guestSheet, cols).filter(g => g.label === guestLabel);
    if (matches.length === 0) return refuse("Invité introuvable dans la liste des invités.");
    if (matches.length > 1) return refuse("Plusieurs invités portent ce nom : remplir leur ligne à la main.");

    const stored = JSON.parse(values[TO_SORT_DATA_COL - 1]);
    writeAnswer(guestSheet, cols, matches[0].row, stored.person, stored.group, new Date(stored.date), stored.isRespondent);
    status.setValue(`Rattaché à la ligne ${matches[0].row} le ${formatNow()}`);
  });
}

// ---------- Writing ----------

// Tipi places are for the whole household: written on the respondent's row only.
function writeAnswer(sheet, cols, row, person, group, date, isRespondent) {
  const values = {
    [COL.invitation]: invitationSent(sheet.getRange(row, cols[COL.invitation])),
    [COL.attending]: label(ATTENDANCE, person.attending),
    [COL.diet]: text(person.diet),
    "Date RSVP": date,
    "Répondu par": text(group.name),
    "Téléphone": text(group.phone),
    "Âge": number(person.age),
    "Brunch": label(BRUNCH, person.brunch),
    "Tipi": label(LODGING, group.lodging),
    "Places tipi": isRespondent && group.lodging === "tipi" ? number(group.places) : "",
    "Covoiturage": label(CARPOOL, group.carpool),
    "Places covoit.": number(group.carpoolSeats),
    "Ville covoit.": text(group.carpoolCity),
    "Garde d'enfants": label(YES_NO, group.childcare),
    "Chanson": text(group.song),
    "Message": text(group.message),
  };
  Object.entries(values).forEach(([header, value]) => sheet.getRange(row, cols[header]).setValue(value));
}

function addToSort(ranked, person, group, date, isRespondent) {
  const sheet = sheetByName(TO_SORT_SHEET);
  const row = sheet.getLastRow() + 1;
  const stored = JSON.stringify({ person, group, isRespondent, date: date.toISOString() });
  sheet.getRange(row, 1, 1, TO_SORT_HEADERS.length).setValues([[
    date, text(person.name), text(group.name), label(ATTENDANCE, person.attending), "", false, "", stored,
  ]]);
  // Closest names first, so the right guest is usually at the top of the dropdown.
  const labels = [...new Set(ranked.map(r => r.guest.label))];
  sheet.getRange(row, TO_SORT_GUEST_COL).setDataValidation(
    SpreadsheetApp.newDataValidation().requireValueInList(labels, true).setAllowInvalid(false).build());
  sheet.getRange(row, TO_SORT_VALIDATE_COL).insertCheckboxes();
}

// "Sent" value of the Invitation cell: ticked for a checkbox, otherwise the dropdown
// option saying sent (Envoyé, Envoyée, Envoyées...), not "À envoyer" nor "Non envoyée".
function invitationSent(cell) {
  const rule = cell.getDataValidation();
  const type = rule && rule.getCriteriaType();
  if (type === SpreadsheetApp.DataValidationCriteria.CHECKBOX) return true;
  const options = type === SpreadsheetApp.DataValidationCriteria.VALUE_IN_LIST ? rule.getCriteriaValues()[0]
    : type === SpreadsheetApp.DataValidationCriteria.VALUE_IN_RANGE ? rule.getCriteriaValues()[0].getValues().flat()
    : [];
  const sent = options.find(option => /envoy[ée]e?s?(?![a-z])/i.test(option) && !/(non|pas)\s+envoy/i.test(option));
  if (sent) return sent;
  throw new Error(`no "sent" value for the Invitation cell ${cell.getA1Notation()}`);
}

function label(map, code) {
  if (!(code in map)) throw new Error(`unknown value: ${code}`);
  return map[code];
}

// Free text from the form; a leading = + - @ would make Sheets read it as a formula.
function text(value) {
  return /^[=+\-@]/.test(value) ? `'${value}` : value;
}

function number(value) {
  return value === "" ? "" : Number(value);
}

// ---------- Name matching ----------

function readGuests(sheet, cols) {
  const count = sheet.getLastRow() - FIRST_GUEST_ROW + 1;
  if (count <= 0) return [];
  const firstNames = sheet.getRange(FIRST_GUEST_ROW, cols[COL.firstName], count, 1).getValues();
  const lastNames = sheet.getRange(FIRST_GUEST_ROW, cols[COL.lastName], count, 1).getValues();
  return firstNames
    .map((first, i) => {
      const firstName = String(first[0]).trim();
      const lastName = String(lastNames[i][0]).trim();
      return {
        row: FIRST_GUEST_ROW + i,
        label: `${firstName} ${lastName}`.trim(),
        forms: [normalize(`${firstName} ${lastName}`), normalize(`${lastName} ${firstName}`)],
      };
    })
    .filter(g => g.label);
}

// Guests sorted by similarity to name, best first. Order of first and last name does not matter.
function rankGuests(guests, name) {
  const typed = normalize(name);
  return guests
    .map(guest => ({ guest, score: Math.max(...guest.forms.map(form => similarity(typed, form))) }))
    .sort((a, b) => b.score - a.score);
}

// A unique exact match always counts; otherwise the best guess must be close and clearly ahead.
function isConfident(best, second) {
  if (!best) return false;
  if (best.score === 1) return !second || second.score < 1;
  return best.score >= MIN_SCORE && (!second || best.score - second.score >= MIN_MARGIN);
}

// Lowercase, no accents, punctuation and hyphens as single spaces.
function normalize(value) {
  return String(value).toLowerCase()
    .replace(/œ/g, "oe").replace(/æ/g, "ae")
    .normalize("NFD").replace(/\p{M}/gu, "")
    .replace(/[^a-z0-9]+/g, " ").trim();
}

function similarity(a, b) {
  const length = Math.max(a.length, b.length);
  return length === 0 ? 0 : 1 - levenshtein(a, b) / length;
}

function levenshtein(a, b) {
  let previous = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const current = [i];
    for (let j = 1; j <= b.length; j++) {
      current[j] = Math.min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
    previous = current;
  }
  return previous[b.length];
}

// ---------- Setup (run once from the editor) ----------

function setup() {
  const spreadsheet = SpreadsheetApp.getActiveSpreadsheet();
  const guestSheet = sheetByName(GUESTS_SHEET);
  if (!(RSVP_HEADERS[0] in headerMap(guestSheet))) addRsvpColumns(guestSheet);
  guestColumns(guestSheet); // throws if a column is missing

  createSheet(spreadsheet, HISTORY_SHEET, HISTORY_HEADERS);
  const toSort = createSheet(spreadsheet, TO_SORT_SHEET, TO_SORT_HEADERS);
  toSort.hideColumns(TO_SORT_DATA_COL);

  const hasTrigger = ScriptApp.getProjectTriggers().some(t => t.getHandlerFunction() === "onValidate");
  if (!hasTrigger) ScriptApp.newTrigger("onValidate").forSpreadsheet(spreadsheet).onEdit().create();
}

function addRsvpColumns(sheet) {
  const headers = headerMap(sheet);
  const start = requireColumn(headers, COL.notes) + 1;
  sheet.insertColumnsAfter(start - 1, RSVP_HEADERS.length);
  sheet.getRange(HEADER_ROW, start, 1, RSVP_HEADERS.length).setValues([RSVP_HEADERS]);

  // Merged "RSVP" block in row 1, styled like the "DÉTAILS" block.
  const style = sheet.getRange(1, requireColumn(headers, COL.detailsBlock));
  sheet.getRange(1, start, 1, RSVP_HEADERS.length).merge().setValue("RSVP")
    .setBackground(style.getBackground()).setFontColor(style.getFontColor())
    .setFontFamily(style.getFontFamily()).setFontSize(style.getFontSize())
    .setFontWeight(style.getFontWeight()).setHorizontalAlignment(style.getHorizontalAlignment())
    .setVerticalAlignment(style.getVerticalAlignment());

  // Keep the leading 0 of phone numbers.
  const phoneCol = start + RSVP_HEADERS.indexOf("Téléphone");
  sheet.getRange(FIRST_GUEST_ROW, phoneCol, sheet.getMaxRows() - FIRST_GUEST_ROW + 1, 1).setNumberFormat("@");
}

function createSheet(spreadsheet, name, headers) {
  let sheet = spreadsheet.getSheetByName(name);
  if (!sheet) {
    sheet = spreadsheet.insertSheet(name);
    sheet.appendRow(headers);
    sheet.getRange(1, 1, 1, headers.length).setFontWeight("bold");
    sheet.setFrozenRows(1);
  }
  return sheet;
}

// ---------- Helpers ----------

// Header text (trimmed) -> 1-based column, for row 2 of the guest sheet.
function headerMap(sheet) {
  const row = sheet.getRange(HEADER_ROW, 1, 1, sheet.getLastColumn()).getValues()[0];
  const map = {};
  row.forEach((header, i) => {
    const key = String(header).trim();
    if (key && !(key in map)) map[key] = i + 1;
  });
  return map;
}

function guestColumns(sheet) {
  const headers = headerMap(sheet);
  const cols = {};
  [...Object.values(COL), ...RSVP_HEADERS].forEach(header => { cols[header] = requireColumn(headers, header); });
  return cols;
}

function requireColumn(headers, header) {
  if (!(header in headers)) throw new Error(`column not found in "${GUESTS_SHEET}" row ${HEADER_ROW}: ${header}`);
  return headers[header];
}

function sheetByName(name) {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(name);
  if (!sheet) throw new Error(`sheet not found: ${name} (run setup)`);
  return sheet;
}

function withLock(fn) {
  const lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    return fn();
  } finally {
    lock.releaseLock();
  }
}

function formatNow() {
  const timeZone = SpreadsheetApp.getActiveSpreadsheet().getSpreadsheetTimeZone();
  return Utilities.formatDate(new Date(), timeZone, "dd.MM.yyyy HH:mm");
}

function json(payload) {
  return ContentService.createTextOutput(JSON.stringify(payload)).setMimeType(ContentService.MimeType.JSON);
}
