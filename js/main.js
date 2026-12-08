// URL of the deployed Google Apps Script web app (see README, "Brancher le RSVP").
const RSVP_ENDPOINT = "https://script.google.com/macros/s/AKfycbxMuQegyEOc_BEOARyRoL6D2eQtQ63sZDuyih5BnPMmQSEjk1E4eu_FKw0a_k-slDCx/exec";

const WEDDING_DATE = new Date("2027-10-16T14:00:00+02:00");
// From these dates (Paris time) the sticky button leads to the photos, then the RSVP form is hidden.
const PHOTOS_FROM = new Date("2027-10-13T00:00:00+02:00");
const RSVP_CLOSED_FROM = new Date("2027-10-18T00:00:00+02:00");
const SUPPORTED_LANGS = ["fr", "en"];
const LANG_STORAGE_KEY = "lang";

let currentLang = "fr";

function t(key) {
  const value = window.TRANSLATIONS[currentLang][key];
  if (value === undefined) throw new Error(`Missing translation: ${currentLang}.${key}`);
  return value;
}

// ---------- i18n ----------

function detectLang() {
  try {
    const saved = localStorage.getItem(LANG_STORAGE_KEY);
    if (SUPPORTED_LANGS.includes(saved)) return saved;
  } catch (_) { /* storage unavailable: fall through to browser language */ }
  return navigator.language.toLowerCase().startsWith("fr") ? "fr" : "en";
}

function translate(root) {
  root.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
  root.querySelectorAll("[data-i18n-html]").forEach(el => { el.innerHTML = t(el.dataset.i18nHtml); });
  root.querySelectorAll("[data-i18n-placeholder]").forEach(el => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  root.querySelectorAll("[data-i18n-aria]").forEach(el => { el.setAttribute("aria-label", t(el.dataset.i18nAria)); });
  root.querySelectorAll("[data-i18n-alt]").forEach(el => { el.alt = t(el.dataset.i18nAlt); });
}

function applyLang(lang) {
  currentLang = lang;
  document.documentElement.lang = lang;
  translate(document);
  document.querySelectorAll("[data-lang]").forEach(btn => {
    btn.setAttribute("aria-pressed", String(btn.dataset.lang === lang));
  });
  updateCountdown();
}

function initLangSwitch() {
  document.querySelectorAll("[data-lang]").forEach(btn => {
    btn.addEventListener("click", () => {
      applyLang(btn.dataset.lang);
      try { localStorage.setItem(LANG_STORAGE_KEY, btn.dataset.lang); } catch (_) { /* not persisted */ }
    });
  });
}

// ---------- Mobile menu ----------

function initMenu() {
  const toggle = document.querySelector(".menu-toggle");
  const nav = document.getElementById("nav");
  const setOpen = open => {
    nav.classList.toggle("open", open);
    toggle.setAttribute("aria-expanded", String(open));
  };
  toggle.addEventListener("click", () => setOpen(!nav.classList.contains("open")));
  nav.querySelectorAll("a").forEach(a => a.addEventListener("click", () => setOpen(false)));
}

// ---------- Countdown ----------

function updateCountdown() {
  const diff = WEDDING_DATE - Date.now();
  const box = document.querySelector(".countdown");
  if (diff <= 0) {
    box.textContent = t("cd.done");
    return;
  }
  const minutes = Math.floor(diff / 60000);
  document.getElementById("cd-days").textContent = Math.floor(minutes / 1440);
  document.getElementById("cd-hours").textContent = Math.floor((minutes % 1440) / 60);
  document.getElementById("cd-minutes").textContent = minutes % 60;
}

// ---------- RSVP ----------

// Value of the first visible field matching selector in root (checked one for radios), or "".
function fieldValue(root, selector) {
  const el = [...root.querySelectorAll(selector)]
    .find(el => !el.closest("[hidden]") && (el.type !== "radio" || el.checked));
  return el ? el.value.trim() : "";
}

// Builds the payload sent to the Apps Script. Hidden or empty fields are "".
// {
//   lang: "fr" | "en", website (honeypot, empty for humans),
//   name, phone,                      // respondent
//   people: [                         // respondent first, then each named companion
//     { name, age, attending: "oui" | "non" | "incertain", diet, brunch: "oui" | "non" | "incertain" | "" }
//   ],                                // age: only for children (respondent: "")
//   childcare: "oui" | "non" | "",    // asked only when an attending companion has an age
//   lodging: "tipi" | "autre" | "incertain" | "",
//   places,                           // tipi places, "1" when only one person attends
//   carpool: "besoin" | "propose" | "non" | "incertain" | "", carpoolSeats, carpoolCity,
//   song, message
// }
function collectRsvp(form) {
  const value = name => fieldValue(form, `[name=${name}]`);
  const people = [{ name: value("name"), age: "", attending: value("attending"), diet: value("diet"), brunch: value("brunch") }];
  form.querySelectorAll(".guest-row").forEach(row => {
    const name = fieldValue(row, ".g-name");
    if (!name || row.closest("[hidden]")) return;
    people.push({
      name,
      age: fieldValue(row, ".g-age"),
      attending: fieldValue(row, ".g-attending"),
      diet: fieldValue(row, ".g-diet"),
      brunch: fieldValue(row, ".g-brunch"),
    });
  });
  const lodging = value("lodging");
  const severalAttending = people.filter(p => p.attending === "oui").length > 1;
  return {
    lang: currentLang,
    website: value("website"),
    name: value("name"),
    phone: value("phone"),
    people,
    childcare: value("childcare"),
    lodging,
    places: lodging === "tipi" && !severalAttending ? "1" : value("places"),
    carpool: value("carpool"),
    carpoolSeats: value("carpoolSeats"),
    carpoolCity: value("carpoolCity"),
    song: value("song"),
    message: value("message"),
  };
}

const isIntBetween = (value, min, max) => /^\d+$/.test(value) && Number(value) >= min && Number(value) <= max;

function initRsvp() {
  const form = document.getElementById("rsvp-form");
  if (Date.now() >= RSVP_CLOSED_FROM) {
    form.hidden = true;
    return;
  }
  const status = form.querySelector(".form-status");
  const submit = form.querySelector("button[type=submit]");
  const guestList = form.querySelector(".guest-list");
  const guestTemplate = document.getElementById("guest-row");
  let guestCount = 0;

  // Elements with data-show-if="field=a|b" are shown only when that field has one of those values;
  // with data-show-if="field", as soon as that field has any value.
  // The group questions depend on who attends, so they are handled from the collected people.
  const updateVisibility = () => {
    form.querySelectorAll("[data-show-if]").forEach(el => {
      const [name, values] = el.dataset.showIf.split("=");
      const current = form.elements[name].value;
      el.hidden = values === undefined ? !current : !values.split("|").includes(current);
    });
    guestList.querySelectorAll(".guest-row").forEach(row => {
      row.querySelector(".g-if-attending").hidden = fieldValue(row, ".g-attending") !== "oui";
    });
    const attending = collectRsvp(form).people.filter(p => p.attending === "oui");
    form.querySelector(".if-group").hidden = attending.length === 0;
    form.querySelector(".if-children").hidden = !attending.some(p => p.age);
    form.querySelector(".if-several").hidden = attending.length < 2 || fieldValue(form, "[name=lodging]") !== "tipi";
    form.elements.places.max = attending.length;
  };
  form.addEventListener("change", updateVisibility);
  form.addEventListener("input", updateVisibility);

  const addGuestRow = () => {
    const row = guestTemplate.content.firstElementChild.cloneNode(true);
    guestCount += 1;
    // Radios need a name unique to the row to form their own group.
    row.querySelectorAll("input[type=radio]").forEach(el => { el.name = `guest${guestCount}-${el.dataset.name}`; });
    translate(row);
    row.querySelector(".remove-guest").addEventListener("click", () => {
      row.remove();
      updateVisibility();
    });
    guestList.append(row);
    return row;
  };
  form.querySelector(".add-guest").addEventListener("click", () => addGuestRow().querySelector("input").focus());

  const resetGuests = () => guestList.replaceChildren();

  const setStatus = (key, kind) => {
    status.textContent = t(key);
    status.dataset.kind = kind;
  };

  // Shows the error, outlines the faulty field (an input or a fieldset of radios) and brings it into view.
  const fail = (key, field) => {
    setStatus(key, "error");
    field.classList.add("invalid");
    field.scrollIntoView({ behavior: "smooth", block: "center" });
    (field.matches("input") ? field : field.querySelector("input")).focus({ preventScroll: true });
  };
  const clearInvalid = () => form.querySelectorAll(".invalid").forEach(el => el.classList.remove("invalid"));
  form.addEventListener("change", clearInvalid);
  form.addEventListener("input", clearInvalid);

  // After a successful reply the form gives way to a thank-you box, which can bring it back.
  const done = document.getElementById("rsvp-done");
  done.querySelector("button").addEventListener("click", () => {
    done.hidden = true;
    form.hidden = false;
    form.scrollIntoView({ behavior: "smooth" });
  });

  form.addEventListener("submit", async event => {
    event.preventDefault();
    clearInvalid();

    const data = collectRsvp(form);
    const attendingCount = data.people.filter(p => p.attending === "oui").length;
    const rows = [...guestList.querySelectorAll(".guest-row")];
    if (!data.name || !data.phone || !data.people[0].attending) {
      const field = !data.name ? form.elements.name
        : !data.phone ? form.elements.phone
        : form.elements.attending[0].closest("fieldset");
      fail("rsvp.invalid", field);
      return;
    }
    const rowWithoutAnswer = rows.find(row => fieldValue(row, ".g-name") && !fieldValue(row, ".g-attending"));
    if (rowWithoutAnswer) {
      fail("rsvp.invalidGuests", rowWithoutAnswer.querySelector(".g-attending").closest("fieldset"));
      return;
    }
    const badAge = rows.map(row => row.querySelector(".g-age"))
      .find(input => fieldValue(input.closest(".guest-row"), ".g-name") && input.value.trim() && !isIntBetween(input.value.trim(), 0, 17));
    if (badAge) {
      fail("rsvp.invalidAge", badAge);
      return;
    }
    if (data.lodging === "tipi" && !isIntBetween(data.places, 1, attendingCount)) {
      fail("rsvp.invalidPlaces", form.elements.places);
      return;
    }
    if (data.carpool === "propose" && !isIntBetween(data.carpoolSeats, 1, 8)) {
      fail("rsvp.invalidSeats", form.elements.carpoolSeats);
      return;
    }
    if (!RSVP_ENDPOINT) {
      setStatus("rsvp.notConfigured", "error");
      return;
    }

    submit.disabled = true;
    setStatus("rsvp.sending", "info");
    try {
      // text/plain avoids the CORS preflight, which Apps Script does not handle.
      const response = await fetch(RSVP_ENDPOINT, {
        method: "POST",
        headers: { "Content-Type": "text/plain;charset=utf-8" },
        body: JSON.stringify(data),
      });
      const result = await response.json();
      if (!result.ok) throw new Error(result.error);
      form.reset();
      resetGuests();
      updateVisibility();
      status.textContent = "";
      form.hidden = true;
      done.hidden = false;
      done.scrollIntoView({ behavior: "smooth", block: "center" });
    } catch (err) {
      console.error("RSVP submission failed:", err);
      setStatus("rsvp.error", "error");
    } finally {
      submit.disabled = false;
    }
  });
}

// ---------- Sticky button ----------

// Leads to the RSVP until PHOTOS_FROM, then to the shared photo folder.
// Hidden while its section is on screen, where it would sit next to the same button.
function initStickyButton() {
  const photos = Date.now() >= PHOTOS_FROM;
  const [rsvpButton, photosButton] = document.querySelectorAll(".btn-sticky");
  const button = photos ? photosButton : rsvpButton;
  rsvpButton.hidden = photos;
  photosButton.hidden = !photos;
  new IntersectionObserver(([entry]) => button.classList.toggle("is-hidden", entry.isIntersecting))
    .observe(document.getElementById(photos ? "photos" : "rsvp"));
}

// ---------- Reveal bank details and phone numbers ----------

// Kept base64-encoded in the HTML so that simple scrapers don't harvest them.
function initReveal() {
  document.querySelectorAll(".reveal").forEach((button) => {
    button.addEventListener("click", () => {
      const target = button.previousElementSibling;
      const value = atob(target.dataset.secret);
      if ("tel" in target.dataset) {
        const link = document.createElement("a");
        link.href = "tel:" + value.replace(/\s/g, "");
        link.textContent = value;
        target.replaceChildren(link);
      } else {
        target.textContent = value;
      }
      button.remove();
    });
  });

  const bankButton = document.querySelector(".reveal-bank");
  bankButton.addEventListener("click", () => {
    const bank = document.querySelector(".bank");
    bank.querySelectorAll("[data-secret]").forEach((el) => { el.textContent = atob(el.dataset.secret); });
    bank.removeAttribute("hidden");
    bankButton.remove();
  });
}

// ---------- IBAN copy ----------

function initIbanCopy() {
  const button = document.querySelector(".copy-iban");
  button.addEventListener("click", async () => {
    await navigator.clipboard.writeText(document.querySelector(".iban-value").textContent.replace(/\s/g, ""));
    button.textContent = t("gifts.copied");
    setTimeout(() => { button.textContent = t("gifts.copy"); }, 2000);
  });
}

// ---------- Boot ----------

initLangSwitch();
initMenu();
initRsvp();
initStickyButton();
initReveal();
initIbanCopy();
applyLang(detectLang());
setInterval(updateCountdown, 30000);
