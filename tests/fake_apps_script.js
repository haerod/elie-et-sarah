// In-memory stand-ins for the Apps Script services used by apps-script/Code.gs.
// Only what Code.gs calls is implemented. Rows and columns are 1-based, like in Sheets.

class FakeRange {
  constructor(sheet, row, col, numRows, numCols) {
    Object.assign(this, { sheet, row, col, numRows, numCols });
  }
  getSheet() { return this.sheet; }
  getRow() { return this.row; }
  getColumn() { return this.col; }
  getNumRows() { return this.numRows; }
  getNumColumns() { return this.numCols; }
  getValue() { return this.sheet.get(this.row, this.col); }
  getValues() {
    return Array.from({ length: this.numRows }, (_, i) =>
      Array.from({ length: this.numCols }, (_, j) => this.sheet.get(this.row + i, this.col + j)));
  }
  setValue(value) {
    for (let i = 0; i < this.numRows; i++)
      for (let j = 0; j < this.numCols; j++) this.sheet.set(this.row + i, this.col + j, value);
    return this;
  }
  setValues(values) {
    if (values.length !== this.numRows || values.some(r => r.length !== this.numCols)) {
      throw new Error("setValues: size does not match the range");
    }
    values.forEach((r, i) => r.forEach((v, j) => this.sheet.set(this.row + i, this.col + j, v)));
    return this;
  }
  setDataValidation(rule) { this.sheet.validations[`${this.row},${this.col}`] = rule; return this; }
  insertCheckboxes() {
    this.sheet.checkboxes.push(`${this.row},${this.col}`);
    return this.setValue(false);
  }
}

class FakeSheet {
  constructor(name, rows) {
    this.name = name;
    this.cells = rows.map(r => [...r]);
    this.validations = {};
    this.checkboxes = [];
  }
  getName() { return this.name; }
  get(row, col) {
    const value = (this.cells[row - 1] || [])[col - 1];
    return value === undefined || value === null ? "" : value;
  }
  set(row, col, value) {
    while (this.cells.length < row) this.cells.push([]);
    const r = this.cells[row - 1];
    while (r.length < col) r.push("");
    r[col - 1] = value;
  }
  getLastRow() {
    for (let i = this.cells.length; i > 0; i--) if (this.cells[i - 1].some(v => v !== "")) return i;
    return 0;
  }
  getLastColumn() { return Math.max(0, ...this.cells.map(r => r.length)); }
  appendRow(values) {
    const row = this.getLastRow() + 1;
    values.forEach((v, j) => this.set(row, j + 1, v));
  }
  getRange(row, col, numRows = 1, numCols = 1) { return new FakeRange(this, row, col, numRows, numCols); }
}

const fake = {
  sheets: {},
  // Plain copy of every sheet for the test, dates as {date: iso}.
  dump() {
    const plain = v => (v instanceof Date ? { date: v.toISOString() } : v);
    return Object.fromEntries(Object.values(this.sheets).map(s => [s.name, {
      cells: s.cells.map(r => r.map(plain)),
      validations: s.validations,
      checkboxes: s.checkboxes,
    }]));
  },
  reset(sheets) {
    this.sheets = Object.fromEntries(Object.entries(sheets).map(([name, rows]) => [name, new FakeSheet(name, rows)]));
  },
};

const SpreadsheetApp = {
  getActiveSpreadsheet: () => ({
    getSheetByName: name => fake.sheets[name] || null,
    getSpreadsheetTimeZone: () => "Europe/Paris",
  }),
  newDataValidation: () => {
    const rule = {};
    const builder = {
      requireValueInList(list, showDropdown) { rule.list = list; rule.showDropdown = showDropdown; return builder; },
      setAllowInvalid(allow) { rule.allowInvalid = allow; return builder; },
      build: () => rule,
    };
    return builder;
  },
};

const LockService = { getScriptLock: () => ({ waitLock() {}, releaseLock() {} }) };

const ContentService = {
  MimeType: { JSON: "application/json" },
  createTextOutput: content => ({ content, mimeType: null, setMimeType(type) { this.mimeType = type; return this; } }),
};

const Utilities = {
  formatDate: (date, timeZone, format) => `${format}@${timeZone}`,
};

// Calls doPost like the web app does and returns the parsed JSON answer.
function post(data) {
  const output = doPost({ postData: { contents: typeof data === "string" ? data : JSON.stringify(data) } });
  if (output.mimeType !== ContentService.MimeType.JSON) throw new Error("answer is not JSON");
  return JSON.parse(output.content);
}

// Simulates the couple editing one cell of "À trier", then the onEdit trigger.
function editToSort(row, col, value) {
  const range = fake.sheets["À trier"].getRange(row, col);
  range.setValue(value);
  onValidate({ range });
}
