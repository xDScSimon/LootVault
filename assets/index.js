/* Private Unboxing session and queue. */
(() => {
  const STATE = "lvUnboxingMode";
  const MONTH = "lvUnboxingMonth";
  const QUEUE = "lvUnboxingQueue";
  const monthPattern = /^\d{4}-(0[1-9]|1[0-2])$/;
  const codePattern = /^[0-9]{8,14}$/;
  const node = (id) => document.getElementById(id);
  const read = (key) => {
    try { return localStorage.getItem(key); }
    catch (e) { return null; }
  };
  function entries() {
    try {
      const rows = JSON.parse(read(QUEUE) || "[]");
      return Array.isArray(rows) ? rows.filter((item) => item &&
        typeof item.id === "string" && codePattern.test(item.barcode) &&
        monthPattern.test(item.month)).slice(0, 100) : [];
    } catch (e) { return []; }
  }
  function saveEntries(rows) {
    try { localStorage.setItem(QUEUE, JSON.stringify(rows)); }
    catch (e) { throw Error("Warteliste konnte auf diesem Gerät nicht gespeichert werden. Der Entwurf bleibt offen."); }
  }
  window.createLootVaultUnboxing = (hooks) => {
    let enabled = read(STATE) === "true";
    let month = read(MONTH);
    if (!monthPattern.test(month)) month = "";
    let current = null;
    let lastQueue = "";
    const status = (message) => { node("unboxingStatus").textContent = message; };

    function rememberMonth(value) {
      if (!monthPattern.test(value)) return;
      month = value;
      try { localStorage.setItem(MONTH, month); }
      catch (e) { status("Box-Monat konnte für den nächsten Start nicht gespeichert werden."); }
    }
    function setEnabled(value) {
      enabled = value;
      if (enabled && (!month || hooks.hasDraft())) rememberMonth(node("month").value);
      if (enabled && month) node("month").value = month;
      hooks.modeChanged(enabled);
      try { localStorage.setItem(STATE, String(enabled)); }
      catch (e) { status("Moduswechsel gilt nur, solange diese Seite geöffnet ist."); }
      refresh();
    }
    function refresh(rebuild = false) {
      const locked = hooks.locked();
      const code = node("barcode").value.trim();
      node("unboxingEnabled").checked = enabled;
      node("unboxingEnabled").disabled = locked;
      node("unboxingReveal").hidden = !enabled || hooks.editing();
      node("unboxingReveal").disabled = locked || !codePattern.test(code) || !node("name").value.trim();
      node("unboxingDefer").hidden = !enabled || hooks.editing();
      node("unboxingDefer").disabled = locked || !codePattern.test(code) || !monthPattern.test(node("month").value);
      const rows = entries();
      const key = JSON.stringify(rows);
      const list = node("unboxingQueue");
      if (key !== lastQueue || rebuild) {
        lastQueue = key;
        list.replaceChildren();
        node("unboxingCount").textContent = "Später ergänzen (" + rows.length + ")";
        for (const item of rows) {
          const line = document.createElement("li");
          const text = document.createElement("span");
          text.textContent = item.month + " · EAN " + item.barcode;
          const resume = document.createElement("button");
          const remove = document.createElement("button");
          for (const button of [resume, remove]) {
            button.type = "button";
            button.className = "secondary";
          }
          resume.textContent = "Ergänzen";
          resume.setAttribute("aria-label", "EAN " + item.barcode + " aus " + item.month + " ergänzen");
          remove.textContent = "Entfernen";
          remove.setAttribute("aria-label", "EAN " + item.barcode + " aus " + item.month + " von der Warteliste entfernen");
          resume.onclick = () => {
            if (hooks.locked() || !hooks.prepareResume()) return;
            current = item;
            rememberMonth(item.month);
            if (!enabled) setEnabled(true);
            node("month").value = item.month;
            node("barcode").value = item.barcode;
            node("name").focus();
            status("EAN " + item.barcode + " zum Ergänzen geöffnet. Nach dem Speichern verschwindet sie aus der Warteliste.");
            refresh();
          };
          remove.onclick = () => {
            if (hooks.locked() || !confirm("Diesen Barcode aus der Warteliste entfernen?")) return;
            try {
              saveEntries(entries().filter((row) => row.id !== item.id));
              if (current?.id === item.id) current = null;
              status("Barcode aus der Warteliste entfernt.");
              refresh();
            } catch (e) { status(e.message); }
          };
          line.append(text, " ", resume, " ", remove);
          list.append(line);
        }
      }
      list.querySelectorAll("button").forEach((button) => { button.disabled = locked; });
    }
    function defer(barcode, boxMonth) {
      if (!codePattern.test(barcode) || !monthPattern.test(boxMonth))
        throw Error("Zum Zurücklegen brauchst du einen Barcode und einen gültigen Box-Monat.");
      const rows = entries();
      if (!rows.some((item) => item.barcode === barcode && item.month === boxMonth)) {
        if (rows.length >= 100) throw Error("Warteliste voll. Bitte erst einen Eintrag ergänzen oder entfernen.");
        const id = typeof crypto !== "undefined" && crypto.randomUUID
          ? crypto.randomUUID() : Date.now().toString(36) + Math.random().toString(36).slice(2);
        saveEntries([...rows, { id, barcode, month: boxMonth }]);
      }
      rememberMonth(boxMonth);
      status("EAN " + barcode + " zurückgelegt. Du kannst direkt weiterscannen.");
      node("unboxingQueueDetails").open = true;
      refresh();
    }
    function saved(barcode, boxMonth) {
      if (!current || current.barcode !== barcode || current.month !== boxMonth) return "";
      try {
        saveEntries(entries().filter((row) => row.id !== current.id));
      } catch (e) {
        return "Artikel gespeichert, aber der Wartelisteneintrag konnte nicht entfernt werden.";
      }
      current = null;
      refresh();
      return "";
    }
    node("unboxingEnabled").addEventListener("change", (event) => {
      if (hooks.locked() || (!event.target.checked && hooks.hasDraft() &&
          !confirm("Unboxing beenden? Neue Scans erscheinen wieder automatisch in OBS."))) {
        event.target.checked = enabled;
        return;
      }
      status("");
      setEnabled(event.target.checked);
      if (enabled) node("barcode").focus();
    });
    node("month").addEventListener("change", () => {
      if (enabled && !hooks.editing()) rememberMonth(node("month").value);
      refresh();
    });
    for (const id of ["barcode", "name"]) node(id).addEventListener("input", () => refresh());
    node("unboxingDefer").addEventListener("click", () => {
      if (hooks.locked() || !enabled ||
          (hooks.hasDetails() && !confirm("Nur EAN und Box-Monat merken? Sonstige Entwurfsangaben werden verworfen."))) return;
      try { hooks.defer(); }
      catch (e) { status(e.message); }
    });
    node("unboxingReveal").addEventListener("click", () => {
      if (!hooks.locked() && enabled) hooks.reveal();
    });
    window.addEventListener("storage", (event) => { if (event.key === QUEUE) refresh(true); });
    if (enabled && month) node("month").value = month;
    refresh(true);
    return {
      enabled: () => enabled,
      month: () => month,
      resumed: () => !!current,
      reset: () => { current = null; refresh(); },
      refresh, defer, saved, rememberMonth, status,
    };
  };
})();

/* Box archive: price provenance is explicit, never inferred from an amount. */
(function (global) {
  "use strict";

  const labels = {
    confirmed: "Bestätigt",
    estimate: "Schätzung",
    unknown: "Herkunft offen",
    missing: "Preis fehlt",
  };
  const groups = ["Behalten", "Giveaway", "Nicht mehr vorhanden"];
  const euro = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" });
  const decimal = new Intl.NumberFormat("de-DE");
  const monthFormat = new Intl.DateTimeFormat("de-DE", { month: "long", year: "numeric", timeZone: "UTC" });
  const own = (values, field) => Object.prototype.hasOwnProperty.call(values, field);
  const knownSource = (value) => value === "confirmed" || value === "estimate";
  const hasPrice = (item) => typeof item.price === "number" && Number.isFinite(item.price) && item.price >= 0;
  const groupOf = (item) => item.inventory_group || (groups.includes(item.status) ? item.status : item.in_stock === false ? groups[2] : groups[0]);

  function sourceOf(item) {
    if (!hasPrice(item)) return "missing";
    return knownSource(item.price_basis) ? item.price_basis : "unknown";
  }

  function boxItems(catalog) {
    return catalog.filter((item) => !item.deleted && item.status !== "Wunschliste" && item.inventory_group !== "Wunschliste"
      && /^\d{4}-(0[1-9]|1[0-2])$/.test(item.month));
  }

  function summarize(items) {
    const totals = { units: 0, missing: 0, positions: items.length, byGroup: Object.fromEntries(groups.map(group => [group, 0])) };
    for (const kind of ["confirmed", "estimate", "unknown"]) totals[kind] = { cents: 0, rows: 0 };
    for (const item of items) {
      const quantity = item.qty ?? 1;
      const group = groupOf(item);
      const kind = sourceOf(item);
      totals.units += quantity;
      if (own(totals.byGroup, group)) totals.byGroup[group] += quantity;
      if (kind === "missing") totals.missing++;
      else {
        totals[kind].cents += Math.round(item.price * 100) * quantity;
        totals[kind].rows++;
      }
    }
    return totals;
  }

  // Pure helpers are also useful to the Node regression tests.
  if (typeof module !== "undefined" && module.exports)
    module.exports = { boxItems, summarize, sourceOf };
  if (!global.document) return;

  const doc = global.document;
  const byId = (id) => doc.getElementById(id);
  const el = (tag, text, className) => {
    const node = doc.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const option = (value, label) => {
    const node = el("option", label);
    node.value = value;
    return node;
  };
  const placeholder = (text) => el("p", text, "command-empty");
  const fmtMonth = (month) => monthFormat.format(new Date(month + "-15T00:00:00.000Z"));
  const fmtCents = (cents) => euro.format(cents / 100);
  let entries = [];
  let activeMonth = "";
  let initialized = false;

  let saveBasis;
  const pending = new Set();

  async function setClassification(item, source) {
    if (!saveBasis || pending.has(item.id)) return;
    const basis = source.value;
    pending.add(item.id);
    source.disabled = true;
    const status = byId("boxReviewStatus");
    status.textContent = "Preis-Herkunft wird gespeichert …";
    try {
      await saveBasis(item, basis);
      status.textContent = "Preis-Herkunft gespeichert: " + item.name;
    } catch (error) {
      source.value = sourceOf(item);
      status.textContent = error.message || "Preis-Herkunft konnte nicht gespeichert werden.";
    } finally {
      pending.delete(item.id);
      if (source.isConnected) source.disabled = false;
      const updated = byId("boxReviewItems").querySelector('[data-box-price-id="' + item.id + '"]');
      if (updated) updated.disabled = false;
    }
  }

  function tile(label, value, note) {
    const stat = el("div", undefined, "stat");
    stat.append(el("small", label), el("b", value), el("span", note));
    return stat;
  }

  function drawSummary(summary) {
    const host = byId("boxReviewSummary");
    const number = (value) => decimal.format(value);
    host.replaceChildren(
      tile("Box-Inhalt", number(summary.units) + " Stück", number(summary.positions) + (summary.positions === 1 ? " Position" : " Positionen")),
      ...["confirmed", "estimate", "unknown"].map((kind) => {
        const { rows, cents } = summary[kind];
        return tile(labels[kind], rows ? fmtCents(cents) : "–", rows ? number(rows) + (rows === 1 ? " Position" : " Positionen") : "Keine Positionen");
      }),
      tile("Ohne Preis", number(summary.missing), summary.missing === 1 ? "Position" : "Positionen"),
    );
    byId("boxReviewGroups").textContent = groups.map(group => group + ": " + number(summary.byGroup[group]) + " Stück").join(" · ");
  }

  function drawRow(item) {
    const row = el("li", undefined, "box-review-item");
    const itemInfo = el("div", undefined, "box-review-item-name");
    const detail = el("button", item.name, "link");
    detail.type = "button";
    detail.dataset.action = "detail";
    detail.dataset.id = item.id;
    itemInfo.append(detail, el("small", [item.category, decimal.format(item.qty ?? 1) + " Stück", groupOf(item)].filter(Boolean).join(" · ")));

    const kind = sourceOf(item);
    const value = el("div", undefined, "box-review-item-value");
    value.append(el("strong", hasPrice(item) ? euro.format(item.price) : labels.missing));
    if (hasPrice(item)) {
      const info = el("small", labels[kind] + " · je Stück");
      const source = el("select");
      source.setAttribute("aria-label", "Preis-Herkunft: " + item.name);
      source.append(...["unknown", "confirmed", "estimate"].map((code) => option(code, labels[code])));
      source.value = kind;
      source.dataset.boxPriceId = item.id;
      source.disabled = !saveBasis || pending.has(item.id);
      source.onchange = () => setClassification(item, source);
      value.append(info, source);
    }
    row.append(itemInfo, value);
    return row;
  }

  function paint() {
    const month = byId("boxReviewMonth");
    const host = byId("boxReviewItems");
    const noBox = !activeMonth;
    const items = noBox ? [] : entries.filter((item) => item.month === activeMonth);
    const group = byId("boxReviewGroup").value;
    const missing = byId("boxReviewMissing").checked;
    drawSummary(summarize(items));
    byId("boxReviewFilters").hidden = noBox;
    byId("boxReviewSummary").hidden = noBox;
    byId("boxReviewGroups").hidden = noBox;
    byId("boxReviewEmpty").hidden = !noBox;
    byId("boxReviewEmpty").textContent = "Noch keine Boxen erfasst. Gelöschte Artikel und Wunschlisten zählen nicht als Box-Inhalt.";
    month.disabled = noBox;
    host.replaceChildren();
    if (noBox) return;
    const visible = items.filter(item => (!group || groupOf(item) === group) && (!missing || !hasPrice(item)));
    byId("boxReviewEmpty").hidden = visible.length > 0;
    if (!visible.length) byId("boxReviewEmpty").textContent = "Keine Artikel für diesen Filter.";
    const fragment = doc.createDocumentFragment();
    for (const item of visible) fragment.append(drawRow(item));
    host.append(fragment);
  }

  function render(catalog, preferredMonth, onSaveBasis) {
    if (!byId("screen-boxes")) return;
    if (onSaveBasis) saveBasis = onSaveBasis;
    entries = boxItems(catalog);
    const months = [...new Set(entries.map(item => item.month))].sort().reverse();
    const month = byId("boxReviewMonth");
    if (!initialized) {
      month.onchange = () => { activeMonth = month.value; paint(); };
      byId("boxReviewGroup").onchange = paint;
      byId("boxReviewMissing").onchange = paint;
      initialized = true;
    }
    if (months.includes(preferredMonth)) {
      activeMonth = preferredMonth;
      byId("boxReviewGroup").value = "";
      byId("boxReviewMissing").checked = false;
    }
    else if (!months.includes(activeMonth)) activeMonth = months[0] || "";
    const oldMonths = [...month.options].map(entry => entry.value);
    if (months.length !== oldMonths.length || months.some((value, i) => value !== oldMonths[i]) || !month.options.length)
      month.replaceChildren(...(months.length ? months.map(value => option(value, fmtMonth(value))) : [option("", "Noch keine Box")]));
    month.value = activeMonth;
    paint();
  }

  global.BoxReview = { render };
})(typeof window !== "undefined" ? window : globalThis);

const $ = (id) => document.getElementById(id),
  cats = [
    "Figur",
    "Kleidung",
    "Plüschtier",
    "Tasse",
    "Poster",
    "Gaming",
    "Schlüsselanhänger",
    "Sammlerartikel",
    "Sonstiges",
  ],
  statuses = [
    "Sammlung",
    "Giveaway",
    "Tausch",
    "Verkauf",
    "Verschenkt",
    "Verkauft",
    "Wunschliste",
  ];
const inventoryGroups = [
  "Behalten",
  "Giveaway",
  "Nicht mehr vorhanden",
  "Wunschliste",
];
let data = [],
  editing = null,
  editVersion = "",
  photo = "",
  revision = -1,
  viewMode = "list",
  detailId = null;
const pageSize = 24;
let catalogPage = 0;
const selectedItems = new Set();
let selectionBusy = false;
const fields = [
  "month",
  "name",
  "franchise",
  "category",
  "qty",
  "price",
  "price_basis",
  "status",
  "barcode",
  "notes",
  "in_stock",
  "location",
  "condition",
  "extra_photos",
  "inventory_group",
];
const eur = (n) =>
  n.toLocaleString("de-DE", { style: "currency", currency: "EUR" });
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const opt = (a, first) =>
  (first ? `<option value="">${first}</option>` : "") +
  a.map((x) => `<option>${esc(x)}</option>`).join("");
$("category").innerHTML = opt(cats);
$("category").value = "Sonstiges";
$("status").innerHTML = opt(statuses);
$("filterStatus").innerHTML = opt(statuses, "Alle Status");
$("status").onchange = () => {
  let s = $("status").value;
  if (s === "Giveaway") $("inventory_group").value = "Giveaway";
  else if (s === "Wunschliste") $("inventory_group").value = "Wunschliste";
  else if (["Verschenkt", "Verkauft"].includes(s))
    $("inventory_group").value = "Nicht mehr vorhanden";
  else if ($("in_stock").value === "1") $("inventory_group").value = "Behalten";
  if (["Verschenkt", "Verkauft", "Wunschliste"].includes(s))
    $("in_stock").value = "0";
};
$("in_stock").onchange = () => {
  if ($("in_stock").value === "1") {
    if (["Verschenkt", "Verkauft", "Wunschliste"].includes($("status").value))
      $("status").value = "Sammlung";
    $("inventory_group").value =
      $("status").value === "Giveaway" ? "Giveaway" : "Behalten";
  } else {
    $("inventory_group").value =
      $("status").value === "Wunschliste"
        ? "Wunschliste"
        : "Nicht mehr vorhanden";
  }
};
$("inventory_group").onchange = () => {
  let g = $("inventory_group").value;
  if (g === "Giveaway") {
    $("status").value = "Giveaway";
    $("in_stock").value = "1";
  } else if (g === "Wunschliste") {
    $("status").value = "Wunschliste";
    $("in_stock").value = "0";
  } else if (g === "Nicht mehr vorhanden") $("in_stock").value = "0";
  else {
    if (
      ["Giveaway", "Verschenkt", "Verkauft", "Wunschliste"].includes(
        $("status").value,
      )
    )
      $("status").value = "Sammlung";
    $("in_stock").value = "1";
  }
};
$("month").value =
  (function () {
    try {
      return localStorage.getItem("lootmonth");
    } catch (e) {
      return null;
    }
  })() || new Date().toLocaleDateString("sv-SE").slice(0, 7);
async function api(url, opts) {
  let r = await fetch(url, opts);
  if (r.status === 401) {
    location.replace("/login");
    throw Error("Bitte anmelden");
  }
  if (!r.ok) {
    let e = await r.json().catch(() => ({}));
    const error = Error(
      typeof e.detail === "string"
        ? e.detail
        : "Anfrage fehlgeschlagen: " + r.status,
    );
    error.status = r.status;
    throw error;
  }
  return r.json();
}
let liveSyncEnabled = preference("lvLiveSync", "true") !== "false",
  syncJob = null,
  lastSync = preference("lvLastSync", "");
if (lastSync) $("lastSyncTime").textContent = "Letzter Sync: " + lastSync;

async function externalRefresh() {
  let el = $("externalState");
  try {
    let x = await api("/api/external-backup");
    $("externalNow").disabled = !x.configured;
    el.textContent = !x.configured
      ? "Nicht konfiguriert"
      : (x.status === "error"
          ? "Letzte Prüfung fehlgeschlagen"
          : x.status === "ok"
            ? "Sicherung erfolgreich"
            : "Noch keine Sicherung") +
        (x.last
          ? " · Letzter Erfolg: " + new Date(x.last).toLocaleString("de-DE")
          : "");
  } catch (e) {
    el.textContent = e.message;
    $("externalNow").disabled = true;
  }
}
$("externalNow").onclick = async () => {
  let b = $("externalNow");
  b.disabled = true;
  $("externalState").textContent = "Externe Sicherung läuft …";
  try {
    await api("/api/external-backup", { method: "POST" });
    await externalRefresh();
  } catch (e) {
    $("externalState").textContent = e.message;
    b.disabled = false;
  }
};
$("diagnosticsRun").onclick = async () => {
  let b = $("diagnosticsRun"),
    h = $("diagnosticsResult");
  b.disabled = true;
  h.textContent = "Prüfung läuft …";
  try {
    let r = await api("/api/diagnostics");
    h.replaceChildren();
    let v = document.createElement("p");
    v.textContent =
      "Version " + r.version + " · Python " + r.python + " · " + r.platform;
    h.append(v);
    let camera = {
      name: "Kamera im Browser",
      status: navigator.mediaDevices?.getUserMedia ? "ok" : "warning",
      detail: navigator.mediaDevices?.getUserMedia
        ? "Kamera-API vorhanden; Gerätefreigabe separat testen"
        : "Kamera-API fehlt (HTTPS oder Browserberechtigung prüfen)",
    };
    for (let x of [...r.checks, camera]) {
      let row = document.createElement("p");
      row.textContent =
        { ok: "✓", warning: "⚠", error: "✕" }[x.status] +
        " " +
        x.name +
        " – " +
        x.detail;
      row.style.color =
        x.status === "error"
          ? "#ff7180"
          : x.status === "warning"
            ? "#e7b65a"
            : "var(--green)";
      h.append(row);
    }
  } catch (e) {
    h.textContent = "Diagnose fehlgeschlagen: " + e.message;
  } finally {
    b.disabled = false;
  }
};
function dashboardRender() {
  let active = data.filter((x) => x.in_stock),
    known = active.filter((x) => x.price !== null),
    missing = active.length - known.length,
    groups = Object.create(null);
  for (let x of active)
    groups[x.category || "Sonstiges"] =
      (groups[x.category || "Sonstiges"] || 0) + x.qty;
  let cats = Object.entries(groups).sort((a, b) => b[1] - a[1]);
  $("dashboardSummary").textContent =
    known.length + " Positionen mit Preis · " + missing + " ohne Preis";
  $("dashboardCats").innerHTML =
    cats
      .map(
        ([k, n]) =>
          `<div class="tool-row"><span>${esc(k)}</span><b>${n} Stück</b></div>`,
      )
      .join("") || "<small>Noch kein Bestand.</small>";
  $("dashboardRecent").innerHTML =
    [...data]
      .filter((x) => x.status !== "Wunschliste")
      .sort((a, b) => b.id - a.id)
      .slice(0, 5)
      .map(
        (x) =>
          `<div class="tool-row"><button class="link" type="button" data-action="detail" data-id="${x.id}">${esc(x.name)}</button><small>${esc(x.month)} · ${x.price === null ? "Wert offen" : eur(x.price * x.qty)}</small></div>`,
      )
      .join("") || "<small>Noch keine Artikel.</small>";
}

function syncState(state, msg) {
  $("syncStatus").dataset.state = liveSyncEnabled ? state : "paused";
  $("syncStatus").textContent = msg;
  $("commandSyncStatus").textContent = msg;
  $("commandSyncDot").dataset.state = liveSyncEnabled ? state : "paused";
  $("syncStatus").title = lastSync
    ? "Letzter erfolgreicher Abgleich: " + lastSync
    : "";
}
function syncReady() {
  lastSync = new Date().toLocaleString("de-DE", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  $("lastSyncTime").textContent = "Letzter Sync: " + lastSync;
  store("lvLastSync", lastSync);
  syncState("online", liveSyncEnabled ? "Aktiv" : "Pausiert");
}
function syncButtons() {
  $("syncToggle").checked = liveSyncEnabled;
  $("syncNow").disabled = !!syncJob?.manual;
}
async function load(options = {}) {
  let r = await api("/api/catalog", {
    cache: "no-store",
    signal: options.signal,
  });
  if (options.signal?.aborted) return;
  if (r.revision < revision) return;
  data = r.items;
  revision = r.revision;
  renderCollection();
  render();
  window.giveawayHistory?.refresh();
  syncReady();
}
async function sync(force = false) {
  if (!force && !liveSyncEnabled) return;
  if (syncJob) {
    if (!force || syncJob.manual) return;
    syncJob.controller.abort();
  }
  let job = { manual: force, controller: new AbortController() };
  syncJob = job;
  syncButtons();
  let timer = setTimeout(() => job.controller.abort("timeout"), 15000);
  try {
    if (force) {
      syncState("working", "Manueller Abgleich läuft …");
      await load({ signal: job.controller.signal });
    } else {
      let r = await api("/api/revision", {
        cache: "no-store",
        signal: job.controller.signal,
      });
      if (job.controller.signal.aborted) return;
      if (r.revision !== revision)
        await load({ signal: job.controller.signal });
      else syncReady();
    }
  } catch (e) {
    if (
      syncJob === job &&
      (!job.controller.signal.aborted ||
        job.controller.signal.reason === "timeout")
    )
      syncState(
        "offline",
        liveSyncEnabled
          ? "Verbindung unterbrochen – erneuter Versuch"
          : "Manueller Abgleich fehlgeschlagen · Live-Sync aus",
      );
  } finally {
    clearTimeout(timer);
    if (syncJob === job) {
      syncJob = null;
      syncButtons();
    }
  }
}
$("syncToggle").onchange = (event) => {
  liveSyncEnabled = event.currentTarget.checked;
  store("lvLiveSync", String(liveSyncEnabled));
  if (!liveSyncEnabled) {
    if (syncJob && !syncJob.manual) {
      syncJob.controller.abort();
      syncJob = null;
    }
    syncState(
      "paused",
      syncJob?.manual ? "Manueller Abgleich läuft …" : "Pausiert",
    );
  } else {
    syncState("waiting", "Live-Sync wird verbunden …");
    sync();
  }
  syncButtons();
};
$("syncNow").onclick = () => sync(true);
syncButtons();
function setScreen(name) {
  const screens = {
      dashboard: "screen-dashboard",
      updates: "screen-updates",
      overview: "screen-overview",
      boxes: "screen-boxes",
      inventory: "screen-inventory",
      capture: "screen-capture",
    },
    target = ["giveaways", "wishlist"].includes(name) ? "inventory" : name;
  if (updateInstalling && target !== "updates") return;
  if (!screens[target]) return;
  for (const [key, id] of Object.entries(screens))
    $(id).hidden = key !== target;
  document.querySelectorAll("[data-screen]").forEach((button) => {
    const active = button.dataset.screen === name;
    button.classList.toggle("is-active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  const titles = {
    dashboard: "Command Center",
    updates: "Update Center",
    wishlist: "Wunschliste",
    overview: "Auswertung",
    boxes: "Box-Rückblick",
    inventory: "Mein Inventar",
    capture: editing !== null ? "Artikel bearbeiten" : "Artikel erfassen",
    giveaways: "Giveaway-Pool",
  };
  $("pageTitle").textContent = titles[name] || "LOOTVAULT";
  window.giveawayHistory?.show(name === "giveaways");
  if (target === "updates") loadUpdateSettings();
  if (target === "boxes") renderBoxReview();
}
function catalogEntry(x) {
  const title = esc(x.name);
  const id = x.id;
  const group = x.inventory_group || "Behalten";
  const picture = x.photo_key ? `<img loading="lazy" alt="" src="/api/items/${id}/photo?thumb=true&amp;v=${esc(x.photo_key)}" data-missing-image="remove">` : "";
  // From Uiverse.io by 00Kubi - https://uiverse.io/00Kubi/cowardly-eagle-56
  // MIT License, Copyright (c) kennyotsu (kotsu), 00Kubi (Kubi)
  const cyber = picture ? `<span class="lv-cyber-surface" aria-hidden="true">${picture}<span class="lv-cyber-glare"></span><span class="lv-cyber-scan"></span><span class="lv-cyber-corners"><i></i><i></i><i></i><i></i></span></span>` : "";
  const opts = inventoryGroups.map(name =>
    `<option${name === group ? " selected" : ""}>${esc(name)}</option>`
  ).join("");
  return `<article class="entry"><label class="lv-check item-select" title="Artikel markieren"><input type="checkbox" data-select-item="${id}" aria-label="${title} markieren" ${selectedItems.has(id) ? "checked" : ""}><span class="lv-checkmark" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M20 6L9 17L4 12" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg></span></label><button class="entry-art${cyber ? " lv-cyber-art" : ""}" aria-label="Artikelakte für ${title} öffnen" data-action="detail" data-id="${id}"><span aria-hidden="true">${esc(Array.from(x.name.trim())[0] || "◇")}</span>${cyber}</button>
    <div class="entry-info"><small>${esc(x.franchise || x.category)}</small><button class="entry-name" data-action="detail" data-id="${id}">${title}</button><span>${esc(x.month)} · ${esc(x.category)}</span><button type="button" class="entry-edit" aria-label="${title} bearbeiten" data-action="edit" data-id="${id}"><svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m15 5 4 4M4 20l5-1L20 8a2.8 2.8 0 0 0-4-4L5 15z"/></svg> Bearbeiten</button></div>
    <div class="entry-value"><b>${x.qty} Stück</b><small>${x.price == null ? "Wert offen" : eur(x.price * x.qty)}</small></div>
    <label class="entry-group"><span>Bereich</span><select data-update-group="${id}" aria-label="Inventarbereich für ${title}">${opts}</select></label></article>`;
}
function renderCollection() {
  dashboardRender();
  const byMonth = new Map();
  const byGroup = new Map();
  let units = 0, giveawayUnits = 0, knownValue = 0;
  for (const item of data) {
    const group = item.inventory_group || "Behalten";
    byGroup.set(group, (byGroup.get(group) || 0) + 1);
    if (item.status !== "Wunschliste")
      byMonth.set(item.month, (byMonth.get(item.month) || 0) + item.qty);
    if (!item.in_stock) continue;
    units += item.qty;
    if (group === "Giveaway") giveawayUnits += item.qty;
    knownValue += item.qty * (item.price ?? 0);
  }

  const months = [...byMonth.keys()].sort().reverse();
  const oldMonth = $("filterMonth").value;
  $("filterMonth").innerHTML = opt(months, "Alle Monate");
  $("filterMonth").value = months.includes(oldMonth) ? oldMonth : "";
  $("franchises").innerHTML = opt([
    ...new Set(data.map(item => item.franchise).filter(Boolean)),
  ]);
  $("metricStock").textContent = units.toLocaleString("de-DE");
  $("metricGiveaway").textContent = giveawayUnits.toLocaleString("de-DE");
  $("metricValue").textContent = eur(knownValue);
  $("stats").innerHTML = [
    ["Box-Monate", months.length],
    ["Artikel im Bestand", units],
    ["Bekannter Bestandswert", eur(knownValue)],
    ["Giveaway-Pool", giveawayUnits],
  ]
    .map(([label, value]) => `<div class="stat"><small>${label}</small><b>${value}</b></div>`)
    .join("");
  for (const tab of document.querySelectorAll("[data-group-tab]")) {
    const group = tab.dataset.groupTab;
    tab.querySelector("b").textContent = group ? byGroup.get(group) || 0 : data.length;
  }

  $("commandStock").textContent = units.toLocaleString("de-DE");
  $("commandValue").textContent = eur(knownValue);
  $("commandGiveaway").textContent = giveawayUnits.toLocaleString("de-DE");
  $("commandMonths").textContent = months.length.toLocaleString("de-DE");
  const missingPrices = data.filter(item => item.in_stock && item.price == null).length;
  $("commandPriceNote").textContent = missingPrices ? missingPrices + " Positionen ohne Preis" : "Erfasste Preise";
  const visibleMonths = months.slice(0, 6).reverse();
  const chartMax = Math.max(1, ...visibleMonths.map(m => byMonth.get(m)));
  $("commandChart").innerHTML = visibleMonths.map(m => `<div class="command-chart-row"><span>${esc(m)}</span><div class="command-track"><i style="width:${100 * byMonth.get(m) / chartMax}%"></i></div><b>${byMonth.get(m)}</b></div>`).join("") || "<small>Noch keine Boxen erfasst.</small>";
  $("commandGroups").innerHTML = inventoryGroups.map(group => {
    const n = byGroup.get(group) || 0;
    return `<div class="command-group"><div><span>${esc(group)}</span><b>${n}</b></div><div class="command-track"><i style="width:${data.length ? 100 * n / data.length : 0}%"></i></div></div>`;
  }).join("");
  $("commandRecent").innerHTML = [...data].filter(x => x.status !== "Wunschliste").sort((a,b) => b.id-a.id).slice(0,6).map(x => {
    const photo = x.photo_key ? `<img loading="lazy" alt="" src="/api/items/${x.id}/photo?thumb=true&amp;v=${esc(x.photo_key)}" data-missing-image="remove">` : "";
    return `<button class="command-item" data-action="detail" data-id="${x.id}"><span class="command-thumb">${esc(Array.from(x.name.trim())[0] || "◇")}${photo}</span><span class="command-item-name"><strong>${esc(x.name)}</strong><small>${esc(x.category)} · ${esc(x.month)}</small></span><span class="command-item-value"><b>${x.price == null ? "Wert offen" : eur(x.price*x.qty)}</b><small>${esc(x.inventory_group || "Behalten")}</small></span></button>`;
  }).join("") || '<p class="command-empty">Dein Inventar ist leer. <button class="secondary" data-screen-link="capture">Ersten Artikel erfassen</button></p>';

  const max = Math.max(1, ...byMonth.values());
  $("chart").innerHTML = months.map(month => {
    const count = byMonth.get(month);
    return `<div><small>${esc(month)} · ${count} Stück</small><i style="width:${(100 * count) / max}%"></i></div>`;
  }).join("") || "<small>Noch keine Boxen erfasst.</small>";

  if (!$("screen-boxes").hidden) renderBoxReview();
  if (detailId !== null && $("detailDialog").open) renderDetail();
}

function render() {
  const month = $("filterMonth").value;
  const status = $("filterStatus").value;
  const group = $("filterGroup").value;
  const stock = $("filterStock").value;
  const query = $("search").value.trim().toLowerCase();
  const matches = data.filter(item =>
    (!month || (item.month === month && item.status !== "Wunschliste")) &&
    (!status || item.status === status) &&
    (!group || item.inventory_group === group) &&
    (!stock || String(Number(!!item.in_stock)) === stock) &&
    (!query || [item.name, item.franchise, item.category, item.barcode, item.notes, item.location, item.condition]
      .join(" ").toLowerCase().includes(query))
  );
  for (const tab of document.querySelectorAll("[data-group-tab]"))
    tab.setAttribute("aria-pressed", String(group === tab.dataset.groupTab));

  const pageCount = Math.max(1, Math.ceil(matches.length / pageSize));
  catalogPage = Math.max(0, Math.min(catalogPage, pageCount - 1));
  const first = catalogPage * pageSize;
  const pageItems = matches.slice(first, first + pageSize);
  const existing = new Set(data.map(item => item.id));
  for (const id of selectedItems) if (!existing.has(id)) selectedItems.delete(id);
  $("pagination").hidden = pageCount === 1;
  $("pageRange").textContent = pageCount === 1 ? "" : `${catalogPage + 1} / ${pageCount}`;
  $("pagePrev").disabled = catalogPage === 0;
  $("pageNext").disabled = catalogPage + 1 === pageCount;
  $("count").textContent = matches.length > pageSize
    ? `${first + 1}–${first + pageItems.length} von ${matches.length} Positionen`
    : `${matches.length} ${matches.length === 1 ? "Position" : "Positionen"} · ${matches.reduce((sum, item) => sum + item.qty, 0)} Stück`;
  $("catalogColumns").hidden = viewMode === "gallery" || matches.length === 0;
  $("list").className = viewMode === "gallery" ? "gallery" : "register";
  $("list").innerHTML = pageItems.map(catalogEntry).join("") || (data.length
    ? '<div class="blank"><h2>Keine passenden Artikel</h2><button class="secondary" data-shortcut="all">Alle Artikel anzeigen</button></div>'
    : '<div class="blank"><h2>Dein Inventar ist leer</h2><button class="secondary" data-screen-link="capture">Ersten Artikel erfassen</button></div>');
  renderSelection();
}

function resetCatalogPage() {
  catalogPage = 0;
  render();
}

function stepCatalogPage(step) {
  catalogPage += step;
  render();
  $("list").scrollIntoView({ block: "nearest" });
  if (document.activeElement === document.body)
    $(step > 0 ? "pagePrev" : "pageNext").focus({ preventScroll: true });
}

$("pagePrev").onclick = () => stepCatalogPage(-1);
$("pageNext").onclick = () => stepCatalogPage(1);

let stockPending = new Set();
async function toggleStock(id) {
  let x = data.find((x) => x.id === id);
  if (!x || stockPending.has(id)) return;
  if (editing === id) {
    alert(
      "Du bearbeitest diesen Artikel gerade. Bitte den Besitzstatus im Formular ändern und speichern.",
    );
    return;
  }
  let next = !x.in_stock;
  if (
    next &&
    ["Verschenkt", "Verkauft", "Wunschliste"].includes(x.status) &&
    !confirm(
      "Artikel wieder in den Bestand aufnehmen und Status auf Sammlung setzen?",
    )
  )
    return;
  stockPending.add(id);
  try {
    await api("/api/items/" + id + "/stock", {
      method: "PATCH",
      headers: { "Content-Type": "application/json", "If-Match": x.version },
      body: JSON.stringify({ in_stock: next }),
    });
    await load();
  } catch (e) {
    alert(e.message);
    await sync();
  } finally {
    stockPending.delete(id);
  }
}
const groupPending = new Set();
async function changeGroup(id, group, select) {
  const x = data.find((item) => item.id === id);
  if (!x || groupPending.has(id)) return;
  if (selectionBusy) { select.value = x.inventory_group || "Behalten"; return; }
  if (editing === id) {
    alert(
      "Du bearbeitest diesen Artikel gerade. Bitte den Inventarbereich im Formular ändern und speichern.",
    );
    select.value = x.inventory_group || "Behalten";
    return;
  }
  if (group === (x.inventory_group || "Behalten")) return;
  let question = "";
  if (group === "Nicht mehr vorhanden" && x.in_stock)
    question = "Artikel aus dem aktiven Bestand nehmen?";
  else if (group === "Wunschliste" && x.inventory_group !== "Wunschliste")
    question =
      "Artikel in die Wunschliste verschieben? Er zählt dann nicht mehr zum Bestand.";
  else if (group === "Behalten" && !x.in_stock)
    question = "Artikel wieder in den aktiven Bestand aufnehmen?";
  if (question && !confirm(question)) {
    select.value = x.inventory_group || "Behalten";
    return;
  }
  groupPending.add(id);
  select.disabled = true;
  try {
    await api("/api/items/" + id + "/group", {
      method: "PATCH",
      headers: { "Content-Type": "application/json", "If-Match": x.version },
      body: JSON.stringify({ inventory_group: group }),
    });
    await load();
  } catch (e) {
    select.value = x.inventory_group || "Behalten";
    alert(e.message);
    await sync();
  } finally {
    groupPending.delete(id);
    if (select.isConnected) select.disabled = false;
  }
}
function showPhoto() {
  $("preview").hidden = !(photo || barcodePhoto);
  $("clearPhoto").hidden = !(photo || barcodePhoto);
  if (photo || barcodePhoto) $("preview").src = photo || barcodePhoto;
  else $("preview").removeAttribute("src");
  scheduleScanUpdate();
}
const photoInputs = ["photoFile", "barcodeFile", "galleryFile"];
let barcodePhoto = "";
let busy = false;
let saving = false;
let photoLoading = false;
let webController = null;
let skipWebForTask = false;
let taskDone = null;
let saveFeedback = "";
let scanEvent = null;
let scanOverlayBusy = false;
let unboxing = null;
let privateUnboxingDraft = false;
const isUnboxingDraft = () => privateUnboxingDraft || !!unboxing?.enabled();
const unboxingLocked = () => busy || saving || photoLoading || scanOverlayBusy || editing !== null || updateInstalling;
function unboxingDetailsStarted() {
  return !!(photo || $("name").value.trim() || $("franchise").value.trim() ||
    $("notes").value.trim() || $("location").value.trim() || $("price").value !== "" ||
    $("qty").value !== "1" || $("status").value !== "Sammlung" ||
    $("inventory_group").value !== "Behalten" || $("condition").value ||
    $("category").value !== "Sonstiges" || $("in_stock").value !== "1" || extraList().length);
}
function deferUnboxingDraft() {
  const code = $("barcode").value.trim();
  unboxing.defer(code, $("month").value);
  reset();
  $("msg").textContent = "EAN " + code + " auf die Warteliste gelegt.";
  $("barcode").focus();
}
async function revealUnboxingDraft() {
  const barcode = $("barcode").value.trim();
  const draft = scanDraft();
  if (!draft.name || !/^[0-9]{8,14}$/.test(barcode)) return;
  if (!Object.hasOwn(draft, "price")) {
    $("scanOverlayStatus").textContent = "Vor der OBS-Freigabe bitte einen gültigen Stückwert eingeben oder das Preisfeld leeren.";
    return;
  }
  scanOverlayBusy = true;
  detachScan();
  saveState();
  $("scanOverlayStatus").textContent = "OBS-Freigabe läuft …";
  try {
    const result = await scanOverlayRequest("/reveal", "POST", { barcode, ...draft });
    $("scanOverlayStatus").textContent = result.id
      ? "OBS · Fund angezeigt. Änderungen werden erst bei erneuter Freigabe sichtbar."
      : "OBS-Übertragung ist deaktiviert. Zuerst OBS-Studio verbinden.";
  } catch (error) {
    $("scanOverlayStatus").textContent = "OBS: " + error.message;
  } finally {
    scanOverlayBusy = false;
    saveState();
  }
}
function saveState() {
  let canSkip = !!webController && !webController.signal.aborted;
  let locked = saving || photoLoading || (busy && !canSkip);
  $("save").disabled = locked;
  $("save").textContent =
    canSkip && !saving
      ? "Jetzt speichern (ohne restliche Suche)"
      : editing
        ? "Speichern & schließen"
        : "Artikel speichern";
  $("saveHint").hidden = !(busy || saving || photoLoading || saveFeedback);
  $("saveHint").textContent = saving
    ? "Artikel wird gespeichert …"
    : photoLoading
      ? "Foto wird vorbereitet …"
      : canSkip
        ? "Online-Suche läuft – Speichern beendet die Suche."
        : busy
          ? "Erkennung läuft …"
          : saveFeedback;
  $("editClose").disabled = busy || saving || photoLoading;
  $("cancel").disabled = busy || saving || photoLoading;
  $("skipWeb").hidden = !webController;
  $("skipWeb").disabled = saving || !canSkip;
  $("scanOverlayUpdate").disabled = scanOverlayBusy || busy || saving || photoLoading ||
    !scanEvent || scanEvent.barcode !== $("barcode").value.trim();
  $("scanOverlayClear").disabled = scanOverlayBusy || busy;
  $("cameraObsSend").disabled = isUnboxingDraft();
  $("cameraObsAuto").disabled = isUnboxingDraft();
  unboxing?.refresh();
}
function readAsImage(file) {
  return new Promise((resolve, reject) => {
    let url = URL.createObjectURL(file),
      im = new Image();
    im.onload = () => resolve({ im, release: () => URL.revokeObjectURL(url) });
    im.onerror = () => {
      URL.revokeObjectURL(url);
      reject(
        Error(
          "Bildformat nicht lesbar. Bitte ein JPEG/PNG wählen oder iPhone-Kamera auf Maximale Kompatibilität stellen.",
        ),
      );
    };
    im.src = url;
  });
}
async function encodePhoto(file) {
  let decoded;
  try {
    if (typeof createImageBitmap === "function") {
      try {
        let im = await createImageBitmap(file);
        decoded = { im, release: () => im.close() };
      } catch (e) {}
    }
    if (!decoded) decoded = await readAsImage(file);
    let im = decoded.im,
      w = im.naturalWidth || im.width,
      h = im.naturalHeight || im.height;
    if (!w || !h) throw Error("Leeres Bild");
    let c = document.createElement("canvas"),
      s = Math.min(1, 2000 / Math.max(w, h));
    c.width = Math.max(1, Math.round(w * s));
    c.height = Math.max(1, Math.round(h * s));
    c.getContext("2d").drawImage(im, 0, 0, c.width, c.height);
    let result = c.toDataURL("image/jpeg", 0.85);
    if (!result.startsWith("data:image/jpeg;base64,"))
      throw Error("Foto konnte nicht umgewandelt werden");
    return result;
  } finally {
    if (decoded) decoded.release();
  }
}
async function receivePhoto(id, mode) {
  let input = $(id),
    file = input.files && input.files[0];
  if (!file) return;
  if (busy || saving || photoLoading) {
    input.value = "";
    return;
  }
  photoLoading = true;
  saveFeedback = "";
  saveState();
  $("msg").textContent = "Foto wird geladen …";
  try {
    let img = await encodePhoto(file);
    photoLoading = false;
    saveState();
    if (mode === "barcode") {
      barcodePhoto = img;
      if (!photo) {
        $("preview").src = img;
        $("preview").hidden = false;
        $("clearPhoto").hidden = false;
      }
      await smartScan(false, barcodePhoto);
    } else {
      photo = img;
      showPhoto();
      if ($("autoScan").checked) await task($("identify"), identifyPhoto);
      else $("msg").textContent = "Foto bereit – jetzt lokal erkennen.";
    }
  } catch (e) {
    $("msg").textContent = e.message || "Foto konnte nicht gelesen werden.";
  } finally {
    photoLoading = false;
    saveState();
    input.value = "";
  }
}
$("photoFile").onchange = () => receivePhoto("photoFile", "product");
$("barcodeFile").onchange = () => receivePhoto("barcodeFile", "barcode");
$("galleryFile").onchange = () => receivePhoto("galleryFile", "product");
$("clearPhoto").onclick = () => {
  photo = "";
  barcodePhoto = "";
  photoInputs.forEach((id) => ($(id).value = ""));
  showPhoto();
};
function reset() {
  detachScan();
  privateUnboxingDraft = false;
  $("scanOverlayStatus").textContent = unboxing?.enabled()
    ? "OBS · Unboxing wartet auf deine Freigabe."
    : "OBS · Automatik wartet auf den nächsten Scan.";
  saveFeedback = "";
  clearResearch();
  $("msg").textContent = "";
  editing = null;
  editVersion = "";
  barcodePhoto = "";
  $("searchLink").hidden = true;
  let m = $("month").value,
    a = $("autoScan").checked,
    w = $("autoWeb").checked,
    series = $("seriesMode").checked;
  let obsAuto = $("cameraObsAuto").checked,
    source = $("cameraSource").value;
  $("form").reset();
  $("cameraObsAuto").checked = obsAuto;
  $("cameraSource").value = source;
  $("seriesMode").checked = series;
  $("category").value = "Sonstiges";
  $("month").value = unboxing?.enabled() && unboxing.month() ? unboxing.month() : m;
  unboxing?.reset();
  $("autoScan").checked = a;
  $("autoWeb").checked = w;
  photo = "";
  $("extra_photos").value = "[]";
  showPhoto();
  renderExtras();
  $("formTitle").textContent = "Neuer Artikel";
  $("cancel").hidden = true;
  saveState();
}
// Reuse the validated capture form in a modal, keeping navigation and filters intact.
let editBaseline = "", editReturnId = null;
function editSnapshot() {
  return JSON.stringify([fields.map(k => $(k).value), photo, barcodePhoto]);
}
function editNotice(message) {
  $("editNotice").textContent = message;
  $("editNotice").hidden = !message;
}
function restoreEditFocus(id) {
  const button = document.querySelector(`#list [data-action="edit"][data-id="${id}"]`);
  (button || $("pageTitle")).focus({preventScroll:true});
}
function closeEditForm() {
  const id = editReturnId;
  stopCamera();
  reset();
  $("screen-capture").append($("form"));
  $("editDialog").close();
  $("newDraft").hidden = false;
  editBaseline = "";
  editReturnId = null;
  return id;
}
function cancelEdit() {
  if (!$("editDialog").open || busy || saving || photoLoading) return;
  if (editSnapshot() !== editBaseline && !confirm("Ungespeicherte Änderungen verwerfen?")) return;
  restoreEditFocus(closeEditForm());
}
$("editClose").onclick = cancelEdit;
$("editDialog").addEventListener("cancel", event => {
  event.preventDefault();
  cancelEdit();
});
async function edit(id) {
  if (busy || saving || photoLoading || $("editDialog").open || updateInstalling) return;
  if (
    (editing !== null || $("name").value.trim() || photo || barcodePhoto) &&
    !confirm("Aktuellen Entwurf verwerfen und Artikel öffnen?")
  )
    return;
  busy = true;
  try {
    let x = await api("/api/items/" + id);
    stopCamera();
    reset();
    editNotice("");
    editing = id;
    editVersion = x.version;
    barcodePhoto = "";
    if (x.category && !cats.includes(x.category)) {
      cats.push(x.category);
      $("category").innerHTML = opt(cats);
    }
    if (
      x.condition &&
      ![...$("condition").options].some((o) => o.value === x.condition)
    )
      $("condition").add(new Option(x.condition, x.condition));
    fields.forEach(
      (k) =>
        ($(k).value = k === "in_stock" ? String(Number(!!x[k])) : (x[k] ?? "")),
    );
    photo = x.photo || "";
    showPhoto();
    renderExtras();
    $("formTitle").textContent = "Artikel bearbeiten";
    $("cancel").hidden = false;
    editBaseline = editSnapshot();
    editReturnId = id;
    $("newDraft").hidden = true;
    $("editFormHost").append($("form"));
    $("editDialogTitle").textContent = "Artikel bearbeiten: " + x.name;
    $("editDialog").showModal();
    $("editDialog").scrollTop = 0;
    $("name").focus({preventScroll:true});
  } catch (e) {
    editNotice("Artikel konnte nicht geöffnet werden: " + e.message);
  } finally {
    busy = false;
    saveFeedback = "";
    saveState();
  }
}
$("cancel").onclick = () => {
  if ($("editDialog").open) cancelEdit();
  else if (!busy && !saving && !photoLoading) reset();
};
$("newDraft").onclick = () => {
  if (
    !busy &&
    !saving &&
    !photoLoading &&
    confirm(
      "Aktuellen Entwurf verwerfen? Gespeicherte Artikel bleiben erhalten.",
    )
  )
    reset();
};
async function del(id) {
  if (busy || saving) return;
  if (
    confirm(
      "Artikel in den Papierkorb verschieben? Du kannst ihn wiederherstellen.",
    )
  ) {
    try {
      await api("/api/items/" + id, {
        method: "DELETE",
        headers: { "If-Match": data.find((x) => x.id === id)?.version || "" },
      });
      await load();
    } catch (e) {
      alert(e.message);
    }
  }
}
$("form").onsubmit = async (e) => {
  e.preventDefault();
  if (saving || photoLoading || (busy && !webController) || (scanOverlayBusy && isUnboxingDraft())) return;
  saveFeedback = "";
  saving = true;
  saveState();
  try {
    if (webController) {
      skipWebForTask = true;
      webController.abort();
      if (taskDone) await taskDone;
    }
    if (!$("form").reportValidity()) return;
    let x = Object.fromEntries(fields.map((k) => [k, $(k).value.trim()]));
    x.qty = Number(x.qty);
    x.in_stock = x.in_stock === "1";
    x.price = x.price === "" ? null : Number(x.price);
    x.photo = photo;
    if (!x.name) {
      saveFeedback = "Bitte Artikelnamen eingeben.";
      return;
    }
    if (stream) {
      armCamera(false);
      scanController?.abort();
      cameraNote(
        "Artikel wird gespeichert. Für den nächsten Artikel Auto-Scan starten.",
      );
    }
    await api("/api/items" + (editing ? "/" + editing : ""), {
      method: editing ? "PUT" : "POST",
      headers: {
        "Content-Type": "application/json",
        ...(editing ? { "If-Match": editVersion } : {}),
      },
      body: JSON.stringify(x),
    });
    const fromUnboxing = isUnboxingDraft() && editing === null;
    const queueWarning = fromUnboxing ? unboxing?.saved(x.barcode, x.month) : "";
    if (fromUnboxing) unboxing?.rememberMonth(x.month);
    try {
      localStorage.setItem("lootmonth", x.month);
    } catch (e) {}
    // Flush the last edits before resetting the draft. OBS failures must
    // never prevent successful inventory storage.
    await flushScanUpdate();
    if ($("editDialog").open) {
      const id = closeEditForm();
      editNotice("✓ Änderungen gespeichert.");
      try { await load(); }
      catch (error) { editNotice("✓ Gespeichert. Inventar konnte noch nicht aktualisiert werden: " + error.message); }
      restoreEditFocus(id);
      return;
    }
    reset();
    await load();
    saveFeedback = queueWarning || "✓ Gespeichert – nächster Loot!";
    $("msg").textContent = saveFeedback;
    if (fromUnboxing) $("barcode").focus();
    else if ($("seriesMode").checked)
      $("photoFile").parentElement.scrollIntoView({
        block: "center",
        behavior: "smooth",
      });
    else if (!matchMedia("(max-width:780px)").matches) $("name").focus();
  } catch (e) {
    $("msg").textContent = e.message;
    saveFeedback = e.message;
  } finally {
    saving = false;
    saveState();
  }
};
["search", "filterMonth", "filterStatus", "filterGroup", "filterStock"].forEach(
  (k) => ($(k).oninput = resetCatalogPage),
);
$("restoreFile").onchange = async () => {
  let file = $("restoreFile").files[0];
  if (!file) return;
  if (busy || saving || photoLoading || backupBusy) {
    $("restoreFile").value = "";
    return;
  }
  backupLock(true);
  try {
    if (
      !confirm(
        "Der gesamte Bestand wird durch die Datei „" +
          file.name +
          "“ ersetzt. Vorher wird eine Sicherung erstellt. Fortfahren?",
      )
    )
      return;
    if (busy || saving || photoLoading)
      throw Error("Bitte laufende Vorgänge zuerst beenden.");
    saving = true;
    saveState();
    try {
      backupStatus("Bestand wird wiederhergestellt …");
      await api("/api/restore", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: file,
      });
      reset();
      await load();
      await refreshBackups();
      backupStatus(
        "Bestand wiederhergestellt. Vorherige SQLite-Sicherung liegt im Backup-Ordner.",
      );
    } finally {
      saving = false;
      saveState();
    }
  } catch (e) {
    backupStatus("Wiederherstellung: " + e.message);
  } finally {
    $("restoreFile").value = "";
    backupLock(false);
  }
};
const scanRequest = (path, img = photo) =>
  api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      photo: img,
      name: $("name").value,
      barcode: $("barcode").value,
    }),
  });
async function task(button, fn) {
  if (busy || saving || photoLoading) return;
  busy = true;
  saveFeedback = "";
  skipWebForTask = false;
  let finishTask;
  taskDone = new Promise((resolve) => (finishTask = resolve));
  saveState();
  let controls = [
    "scan",
    "identify",
    "value",
    "liveScan",
    "manualSearch",
    "cancel",
    "newDraft",
    "clearPhoto",
    "passwordChange",
    "restoreFile",
    ...photoInputs,
  ];
  controls.forEach((id) => ($(id).disabled = true));
  $("msg").textContent = "Verarbeitung läuft …";
  try {
    await fn();
  } catch (e) {
    $("msg").textContent = e.message || "Anfrage fehlgeschlagen";
  } finally {
    busy = false;
    skipWebForTask = false;
    controls.forEach((id) => ($(id).disabled = false));
    taskDone = null;
    finishTask();
    saveState();
  }
}
function applyProduct(r) {
  for (let k of ["name", "franchise", "notes"])
    if (typeof r[k] === "string" && r[k] && !$(k).value.trim())
      $(k).value = r[k].slice(0, k === "name" ? 300 : 500);
  if (cats.includes(r.category) && $("category").value === "Sonstiges")
    $("category").value = r.category;
  scheduleScanUpdate();
}
function clearResearch() {
  $("research").hidden = true;
  $("research").textContent = "";
  $("searchLink").hidden = true;
  $("researchDetails").hidden = true;
  $("researchDetails").open = false;
  $("researchSummary").textContent = "Online-Treffer anzeigen";
}
function setPrice(r) {
  $("price").value = Number(r.price).toFixed(2);
  $("price").dispatchEvent(new Event("input"));
  $("price_basis").value = "estimate";
  let note =
    "Preisvorschlag (Suchtreffer, " +
    new Date().toLocaleDateString("de-DE") +
    "): " +
    r.domain +
    " – " +
    r.url;
  let old = $("notes")
    .value.split("\n")
    .filter((x) => !x.startsWith("Preisvorschlag (Suchtreffer,"))
    .join("\n")
    .trim();
  $("notes").value = [old, note].filter(Boolean).join("\n");
}
function showResearch(r) {
  $("processingOptions").open = true;
  $("researchDetails").hidden = false;
  $("researchSummary").textContent =
    "Online-Recherche: " + (r.results || []).length + " Treffer – anzeigen";
  if (!matchMedia("(max-width:780px)").matches)
    $("researchDetails").open = true;
  let panel = $("research");
  panel.hidden = false;
  panel.replaceChildren();
  let h = document.createElement("h3");
  h.textContent = "Online-Recherche";
  panel.append(h);
  let desc = document.createElement("small");
  desc.textContent =
    r.warning ||
    "Suchtreffer können veraltet sein. Produktvariante und Preis prüfen; keine verifizierten Marktwerte.";
  panel.append(desc);
  if (r.diagnostics?.length) {
    let d = document.createElement("small");
    d.textContent = r.diagnostics.join(" · ");
    panel.append(d);
  }
  for (const row of r.results || []) {
    let box = document.createElement("div");
    box.className = "web-result";
    let a = document.createElement("a");
    a.textContent = row.title;
    a.href = row.url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    box.append(a);
    let source = document.createElement("small");
    source.textContent =
      row.domain +
      " · " +
      (row.provider || "Web") +
      (row.exact_ean
        ? " · EAN im Treffer"
        : row.match
          ? " · Namensübereinstimmung"
          : " · Ungeprüfter Treffer");
    box.append(source);
    let p = document.createElement("p");
    p.textContent = row.snippet;
    box.append(p);
    let use = document.createElement("button");
    use.type = "button";
    use.className = "secondary";
    use.textContent = "Titel übernehmen";
    use.onclick = () => {
      $("name").value = row.title.slice(0, 300);
      if (row.franchise && !$("franchise").value)
        $("franchise").value = row.franchise;
      if (cats.includes(row.category) && $("category").value === "Sonstiges")
        $("category").value = row.category;
      scheduleScanUpdate();
    };
    box.append(use);
    if (row.price != null) {
      let b = document.createElement("button");
      b.type = "button";
      b.textContent = eur(row.price) + " übernehmen";
      b.onclick = () => setPrice(row);
      box.append(b);
    }
    panel.append(box);
  }
}
$("skipWeb").onclick = () => {
  if (webController) {
    skipWebForTask = true;
    webController.abort();
    saveState();
  }
};
async function onlineResearch() {
  if (localModeEnabled()) {
    $("msg").textContent =
      "Lokalbetrieb ist aktiv. Externe Websuche ist ausgeschaltet.";
    return;
  }
  if (skipWebForTask) {
    $("msg").textContent =
      "Online-Suche übersprungen. Vorhandene Angaben bleiben erhalten.";
    return;
  }
  let name = $("name").value.trim(),
    franchise = $("franchise").value.trim(),
    barcode = $("barcode").value.trim();
  let q = [name, barcode, franchise].filter(Boolean).join(" ");
  if (!q) {
    $("msg").textContent =
      "Bitte Produktfoto aufnehmen oder Artikelname/EAN eingeben.";
    return;
  }
  clearResearch();
  $("researchDetails").hidden = false;
  $("researchSummary").textContent = "Online-Recherche läuft …";
  $("researchDetails").open = !matchMedia("(max-width:780px)").matches;
  let link = $("searchLink");
  link.href =
    "https://www.google.de/search?q=" +
    encodeURIComponent(barcode || q + " Preis");
  link.hidden = false;
  link.textContent = "Extern im Browser suchen";
  $("msg").textContent = "Online-Recherche läuft …";
  let controller = new AbortController();
  webController = controller;
  saveState();
  try {
    let r = await api("/api/research", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, franchise, barcode }),
      signal: controller.signal,
    });
    if (controller.signal.aborted)
      throw new DOMException("Abgebrochen", "AbortError");
    if (
      name !== $("name").value.trim() ||
      franchise !== $("franchise").value.trim() ||
      barcode !== $("barcode").value.trim()
    ) {
      $("msg").textContent =
        "Artikeldaten wurden während der Suche geändert. Bitte erneut suchen.";
      return;
    }
    showResearch(r);
    let exact = r.product_suggestion;
    if (!name && exact) $("name").value = exact.title.slice(0, 300);
    let match = r.conflict ? null : (r.results || []).find((x) => x.match);
    if (match) {
      if (!$("franchise").value && match.franchise)
        $("franchise").value = match.franchise;
      if ($("category").value === "Sonstiges" && cats.includes(match.category))
        $("category").value = match.category;
    }
    let priceAdded = false;
    if ($("price").value === "" && r.price_suggestion) {
      setPrice(r.price_suggestion);
      priceAdded = true;
    }
    $("msg").textContent =
      r.warning ||
      (r.results || []).length +
        " Webtreffer. " +
        (priceAdded
          ? "Stückwert vorgeschlagen – bitte prüfen."
          : "Passende Angaben auswählen; vorhandener Preis bleibt erhalten.");
  } catch (e) {
    if (controller.signal.aborted) {
      $("researchSummary").textContent =
        "Online-Suche übersprungen – extern suchen";
      $("msg").textContent =
        "Online-Suche übersprungen. Vorhandene Angaben bleiben erhalten.";
    } else {
      $("researchSummary").textContent =
        "Online-Suche fehlgeschlagen – extern suchen";
      $("msg").textContent =
        "Online-Recherche fehlgeschlagen: " +
        e.message +
        " – lokale Vorschläge bleiben erhalten.";
    }
  } finally {
    if (webController === controller) webController = null;
    scheduleScanUpdate();
    saveState();
  }
}
// Scan events are separate from inventory saving. Only these explicit capture
// flows publish a card; background lookup, editing and live-sync never do.
function scanOverlayRequest(path, method, body) {
  return api("/api/creator/scan" + path, {
    method,
    headers: { "Content-Type": "application/json" },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    signal: AbortSignal.timeout(5000),
  });
}
function detachScan(event = scanEvent, message = "") {
  if (event) clearTimeout(event.timer);
  if (scanEvent !== event) return;
  scanEvent = null;
  if (message) $("scanOverlayStatus").textContent = message;
}
function currentScan(event = scanEvent) {
  return !isUnboxingDraft() && event && event === scanEvent && event.barcode === $("barcode").value.trim();
}
function scanDraft() {
  const values = {
    name: $("name").value.trim().slice(0, 300),
    franchise: $("franchise").value.trim().slice(0, 300),
    category: $("category").value.slice(0, 100),
    photo, // Never use barcodePhoto, extra photos, notes or other private fields.
  };
  const field = $("price");
  if (field.checkValidity() && !field.validity.badInput) {
    const value = field.value === "" ? null : Number(field.value);
    if (value === null || (Number.isFinite(value) && value <= 92233720368547758.07))
      values.price = value;
  }
  return values;
}
function scheduleScanUpdate(event = scanEvent) {
  if (!currentScan(event) || saving) return;
  clearTimeout(event.timer);
  event.retries = 0;
  event.timer = setTimeout(() => flushScanUpdate(event), 350);
}
function flushScanUpdate(event = scanEvent) {
  if (!currentScan(event)) return Promise.resolve();
  clearTimeout(event.timer);
  event.dirty = true;
  if (event.running) return event.running;
  event.running = (async () => {
    while (event.dirty && currentScan(event)) {
      event.dirty = false;
      // Read the latest draft when the request actually starts. Coalesce
      // rapid typing, and send only differences (especially large photos).
      const draft = scanDraft();
      const changes = Object.fromEntries(Object.entries(draft).filter(
        ([key, value]) => value !== event.sent[key] || event.uncertain.has(key),
      ));
      if (!Object.keys(changes).length) continue;
      try {
        Object.keys(changes).forEach((key) => event.uncertain.add(key));
        $("scanOverlayStatus").textContent = "OBS wird aktualisiert …";
        await scanOverlayRequest("/" + encodeURIComponent(event.id), "PATCH", {
          ...changes,
          sequence: ++event.sequence,
        });
        Object.assign(event.sent, changes);
        Object.keys(changes).forEach((key) => event.uncertain.delete(key));
        event.retries = 0;
        if (currentScan(event))
          $("scanOverlayStatus").textContent = "OBS · automatisch synchronisiert";
      } catch (error) {
        if (!currentScan(event)) break;
        if (error.status === 409) {
          detachScan(event, "Dieser Scan ist nicht mehr aktiv. Erneut scannen.");
          break;
        }
        $("scanOverlayStatus").textContent = "OBS: " + error.message;
        // Retry a transient failure once. Leave the inventory workflow usable
        // and let the manual retry button or next edit trigger another attempt.
        if (!saving && (!error.status || error.status >= 500) && event.retries++ < 1) {
          clearTimeout(event.timer);
          event.timer = setTimeout(() => flushScanUpdate(event), 1200);
        }
        break;
      }
    }
  })().finally(() => {
    event.running = null;
    if (currentScan(event) && event.dirty) {
      flushScanUpdate(event);
    }
    saveState();
  });
  return event.running;
}
async function broadcastScan(barcode) {
  detachScan();
  try {
    const result = await scanOverlayRequest("", "POST", { barcode });
    if (result.id && $("barcode").value.trim() === barcode) {
      scanEvent = {
        id: result.id, barcode, sequence: 0, dirty: false, running: null,
        timer: null, retries: 0, uncertain: new Set(),
        // Untouched empty fields must not erase an exact EAN's matched
        // name, price, category or product image on the server.
        sent: { name: "", franchise: "", category: "Sonstiges", price: null, photo: "" },
      };
      $("scanOverlayStatus").textContent = "OBS · Live-Synchronisierung aktiv";
      scheduleScanUpdate();
    } else {
      $("scanOverlayStatus").textContent = result.id
        ? "Barcode geändert – erneut scannen."
        : "OBS-Übertragung ist deaktiviert.";
    }
    return scanEvent;
  } catch (error) {
    $("scanOverlayStatus").textContent = "OBS: " + error.message;
    return null;
  } finally {
    saveState();
  }
}
$("scanOverlayUpdate").onclick = async () => {
  if (busy || saving || photoLoading || scanOverlayBusy || !currentScan()) return;
  scanOverlayBusy = true;
  saveState();
  try {
    scanEvent.retries = 0;
    await flushScanUpdate();
  } finally {
    scanOverlayBusy = false;
    saveState();
  }
};
async function clearScanOverlay() {
  // Stop pending draft updates before clearing the global overlay. A request
  // already in flight is either applied before the clear or rejected after it.
  detachScan();
  await scanOverlayRequest("", "DELETE");
  $("scanOverlayStatus").textContent = "OBS-Scan ausgeblendet.";
}
$("scanOverlayClear").onclick = async () => {
  if (scanOverlayBusy || busy) return;
  scanOverlayBusy = true;
  saveState();
  try {
    await clearScanOverlay();
  } catch (error) {
    $("scanOverlayStatus").textContent = "OBS: " + error.message;
  } finally {
    scanOverlayBusy = false;
    saveState();
  }
};
$("barcode").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.isComposing) return;
  event.preventDefault();
  if (event.repeat) return;
  // USB scanners commonly type an EAN followed by Enter.
  task($("value"), lookupCode);
});

async function lookupCode() {
  let code = $("barcode").value.trim();
  if (!/^[0-9]{8,14}$/.test(code))
    throw Error(
      "Bitte eine EAN mit 8–14 Ziffern eingeben oder den Barcode fotografieren.",
    );
  if (isUnboxingDraft()) {
    privateUnboxingDraft = true;
    detachScan(undefined, "OBS · Scan bleibt privat, bis du ihn freigibst.");
  } else {
    await broadcastScan(code);
  }
  let r = await api(
    "/api/lookup/" +
      encodeURIComponent(code) +
      ($("eanOnline").checked ? "" : "?local=true"),
  );
  if ($("barcode").value.trim() !== code) return false;
  applyProduct(r);
  if (unboxing?.enabled() && editing === null && !unboxing.resumed() &&
      r.source === "none" && !unboxingDetailsStarted()) {
    // Store only the EAN and month; neither the scan nor its image is sent to OBS.
    deferUnboxingDraft();
    return true;
  }
  $("msg").textContent =
    r.source === "none"
      ? r.local_only
        ? "Keine passende EAN in deinem Inventar. Artikel lokal ergänzen."
        : (r.warning || "Kein Produkttreffer.") +
          " Produktvorderseite fotografieren oder manuell eingeben."
      : r.source +
        " – Vorschlag prüfen." +
        (r.duplicates
          ? " Bereits " + r.duplicates + " Position(en) im Inventar."
          : "");
  if ($("autoWeb").checked) await onlineResearch();
  return r.source !== "none" || !!$("name").value.trim();
}
async function identifyPhoto() {
  if (!photo) throw Error("Zuerst ein Produktfoto aufnehmen.");
  if (localModeEnabled())
    throw Error(
      "Lokalbetrieb ist aktiv. Bitte Namen, Franchise und Preis manuell ergänzen.",
    );
  clearResearch();
  let r;
  try {
    r = await scanRequest("/api/identify");
    applyProduct(r);
  } catch (e) {
    if (
      $("autoWeb").checked &&
      ($("name").value.trim() || $("barcode").value.trim())
    ) {
      await onlineResearch();
      $("msg").textContent =
        "Fotoerkennung: " + e.message + "\n" + $("msg").textContent;
      return;
    }
    throw e;
  }
  $("msg").textContent = r.name
    ? "Lokaler KI-Vorschlag – bitte prüfen."
    : "Kein eindeutiger Artikel erkannt. Bitte ein schärferes Foto mit sichtbarem Produktnamen aufnehmen.";
  if (
    $("autoWeb").checked &&
    ($("name").value.trim() || $("barcode").value.trim())
  )
    await onlineResearch();
}
async function smartScan(fallback, img = barcodePhoto || photo) {
  await task($("scan"), async () => {
    if (!img) throw Error("Bitte zuerst den Barcode fotografieren.");
    let r = await scanRequest("/api/scan", img);
    if (r.codes.length) {
      if (r.codes.length > 1)
        throw Error(
          "Mehrere Barcodes erkannt – bitte nur den gewünschten EAN fotografieren.",
        );
      if ($("barcode").value.trim() && $("barcode").value.trim() !== r.codes[0])
        throw Error(
          "Anderer Barcode als im Entwurf. Bitte den Artikel speichern oder einen neuen Entwurf beginnen.",
        );
      $("barcode").value = r.codes[0];
      if ((await lookupCode()) || skipWebForTask) return;
    }
    if (fallback) await identifyPhoto();
    else if (!r.codes.length)
      throw Error("Kein Barcode erkannt. Näher fotografieren.");
  });
}
$("scan").onclick = () => smartScan(false);
$("identify").onclick = () => task($("identify"), identifyPhoto);
$("value").onclick = () => task($("value"), lookupCode);
$("passwordChange").onclick = async () => {
  let old = prompt("Aktuelles VaultPW");
  if (old === null) return;
  let next = prompt("Neues Passwort (mindestens 8 Zeichen)");
  if (next === null) return;
  if (next !== prompt("Neues Passwort wiederholen"))
    return alert("Passwörter stimmen nicht überein");
  try {
    await api("/api/password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ old, new: next }),
    });
    location.replace("/login");
  } catch (e) {
    alert(e.message);
  }
};
let stream = null,
  scanning = false,
  cameraRun = 0;
function stopCamera() {
  cameraRun++;
  scanning = false;
  autoCameraScan = false;
  scanController?.abort();
  stream?.getTracks().forEach((t) => t.stop());
  stream = null;
  $("cameraView").srcObject = null;
  $("cameraView").hidden = true;
  $("stopCamera").hidden = true;
  $("smartControls").hidden = true;
}
$("stopCamera").onclick = stopCamera;
window.addEventListener("pagehide", stopCamera);
let secureScannerAddress = "";
function refreshScannerState() {
  let supported = !!(
    window.isSecureContext && navigator.mediaDevices?.getUserMedia
  );
  $("scannerState").textContent = supported
    ? "Live-Kamera verfügbar. Quelle wählen und Kamerazugriff erlauben."
    : "Live-Kamera benötigt eine gültige HTTPS-Verbindung. Foto-Scanner bleibt verfügbar.";
  $("openSecureScanner").hidden = supported || !secureScannerAddress;
  $("connectionOrigin").textContent = location.origin;
  $("connectionCamera").textContent = supported
    ? "Kamera-API verfügbar. Beim Öffnen fragt der Browser nach Zugriff."
    : "Live-Kamera benötigt localhost oder HTTPS.";
  $("connectionScanner").textContent = secureScannerAddress || "Keine HTTPS-Adresse gespeichert";
}
async function loadScannerAddress() {
  try {
    let r = await api("/api/scanner-source");
    secureScannerAddress = r.address || "";
    $("httpsAddress").value = secureScannerAddress;
    refreshScannerState();
  } catch (e) {
    $("scannerState").textContent =
      "Scanner-Einstellungen nicht abrufbar: " + e.message;
    $("connectionScanner").textContent = "Scanner-Adresse nicht abrufbar";
  }
}
function cameraSupported() {
  return !!(
    window.isSecureContext &&
    navigator.mediaDevices?.getUserMedia &&
    navigator.mediaDevices?.enumerateDevices
  );
}
function cameraError(e) {
  return (
    {
      NotAllowedError:
        "Kamerazugriff verweigert. Bitte in den Website-Berechtigungen erlauben.",
      NotFoundError: "Keine passende Kamera gefunden.",
      NotReadableError: "Kamera belegt oder nicht erreichbar.",
      OverconstrainedError:
        "Ausgewählte Kamera nicht verfügbar. Bitte neu suchen.",
    }[e.name] ||
    e.message ||
    "Kamera nicht erreichbar"
  );
}
async function listCameras() {
  if (!cameraSupported()) {
    $("cameraInfo").textContent =
      "Live-Kamera nur über HTTPS oder am PC über localhost. Fotoaufnahme bleibt möglich.";
    return;
  }
  try {
    let devices = (await navigator.mediaDevices.enumerateDevices()).filter(
      (d) => d.kind === "videoinput",
    );
    let select = $("cameraSource"),
      old = preference("lvCameraSource", select.value);
    select.replaceChildren(
      new Option("Automatisch (Rückkamera bevorzugt)", ""),
      new Option("Rückkamera", "back"),
      new Option("Frontkamera", "front"),
    );
    devices
      .filter((d) => d.deviceId)
      .forEach((d, i) =>
        select.add(
          new Option(d.label || "Kamera " + (i + 1), "device:" + d.deviceId),
        ),
      );
    if ([...select.options].some((o) => o.value === old)) select.value = old;
    else if (old.startsWith("device:"))
      $("cameraInfo").textContent =
        "Gespeicherte Kamera nicht verfügbar. Bitte neu auswählen.";
    let labelled = devices.filter((d) => d.label).length;
    $("cameraInfo").textContent = labelled
      ? labelled + " Kamera(s) gefunden – Quelle frei auswählen."
      : "Kameras noch nicht freigegeben. Bitte „Kameras freigeben / suchen“ antippen.";
  } catch (e) {
    $("cameraInfo").textContent = cameraError(e);
  }
}
$("cameraRefresh").onclick = async () => {
  if (!cameraSupported()) {
    $("cameraInfo").textContent =
      "Bitte zuerst die HTTPS-Adresse öffnen (am lokalen PC funktioniert localhost auch).";
    return;
  }
  let preview = null;
  $("cameraRefresh").disabled = true;
  try {
    if (!stream) {
      preview = await navigator.mediaDevices.getUserMedia({
        video: true,
        audio: false,
      });
    }
    await listCameras();
  } catch (e) {
    $("cameraInfo").textContent = cameraError(e);
  } finally {
    preview?.getTracks().forEach((t) => t.stop());
    $("cameraRefresh").disabled = false;
  }
};
$("cameraSource").onchange = () => {
  store("lvCameraSource", $("cameraSource").value);
  if (scanning) {
    if (busy || saving || photoLoading) {
      $("cameraInfo").textContent =
        "Bitte laufende Verarbeitung abschließen und Quelle erneut wählen.";
      return;
    }
    stopCamera();
    $("liveScan").click();
  } else
    $("scannerState").textContent =
      "Kameraquelle gespeichert. Live-Scanner starten.";
};
if (navigator.mediaDevices?.addEventListener)
  navigator.mediaDevices.addEventListener("devicechange", listCameras);
$("openSecureScanner").onclick = () => {
  if (!secureScannerAddress) return;
  if (
    (editing !== null || $("name").value.trim() || photo || barcodePhoto) &&
    !confirm(
      "Beim Wechsel der Adresse geht dein ungespeicherter Entwurf verloren. Fortfahren?",
    )
  )
    return;
  location.assign(secureScannerAddress + "/");
};
$("saveHttps").onclick = async () => {
  try {
    let r = await api("/api/scanner-source", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ address: $("httpsAddress").value }),
    });
    secureScannerAddress = r.address;
    $("httpsAddress").value = r.address;
    $("httpsMessage").textContent = r.address
      ? "Adresse gespeichert. HTTPS muss separat eingerichtet sein."
      : "HTTPS-Adresse entfernt.";
    refreshScannerState();
  } catch (e) {
    $("httpsMessage").textContent = e.message;
  }
};
$("httpsQR").onclick = () => {
  if (!secureScannerAddress) {
    $("httpsMessage").textContent = "Zuerst HTTPS-Adresse speichern.";
    return;
  }
  $("qrAddress").value = secureScannerAddress;
  $("makeQR").click();
};
let autoCameraScan = false,
  scanController = null,
  scanInFlight = false,
  cameraTorchOn = false;
function cameraNote(t) {
  $("cameraStatus").textContent = t;
}
function snapshot(max = 2000, quality = 0.86) {
  let v = $("cameraView");
  if (!stream || !v.videoWidth || !v.videoHeight)
    throw Error("Kamera noch nicht bereit.");
  let c = document.createElement("canvas"),
    scale = Math.min(1, max / Math.max(v.videoWidth, v.videoHeight));
  c.width = Math.round(v.videoWidth * scale);
  c.height = Math.round(v.videoHeight * scale);
  c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
  let img = c.toDataURL("image/jpeg", quality);
  if (img.length > 4000000) throw Error("Foto zu groß.");
  return img;
}
function armCamera(v) {
  autoCameraScan = v;
  $("cameraArm").textContent = v ? "Auto-Scan pausieren" : "Auto-Scan starten";
  cameraNote(
    v
      ? "Automatischer Barcode-Scan aktiv."
      : "Auto-Scan pausiert. Kamera bleibt offen.",
  );
}
async function cameraScan(manual = false) {
  if (!stream || scanInFlight || busy || saving || photoLoading) return;
  let run = cameraRun;
  scanInFlight = true;
  let ctl = new AbortController();
  scanController = ctl;
  let timer = setTimeout(() => ctl.abort(), 10000);
  try {
    let img = snapshot(1600, 0.78);
    let r = await api("/api/scan", {
      method: "POST",
      signal: ctl.signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ photo: img }),
    });
    if (
      ctl.signal.aborted ||
      run !== cameraRun ||
      !stream ||
      busy ||
      saving ||
      photoLoading
    )
      return;
    if (!r.codes.length) {
      if (manual)
        cameraNote("Kein Barcode erkannt. Abstand und Beleuchtung prüfen.");
      return;
    }
    armCamera(false);
    if (r.codes.length !== 1) {
      cameraNote(
        "Mehrere Barcodes – bitte nur einen zeigen und erneut scannen.",
      );
      return;
    }
    if ($("barcode").value.trim() && $("barcode").value.trim() !== r.codes[0]) {
      cameraNote(
        "Anderer Barcode als im Entwurf. Erst speichern oder neuen Entwurf beginnen.",
      );
      return;
    }
    barcodePhoto = img;
    $("barcode").value = r.codes[0];
    cameraNote(
      "EAN " + r.codes[0] + " erkannt. Kamera bleibt für Produktfotos offen.",
    );
    await task($("value"), lookupCode);
  } catch (e) {
    if (run === cameraRun && !ctl.signal.aborted) {
      armCamera(false);
      cameraNote("Scan: " + (e.message || "Anfrage fehlgeschlagen"));
    }
  } finally {
    clearTimeout(timer);
    if (scanController === ctl) scanController = null;
    scanInFlight = false;
  }
}
function caps() {
  return stream?.getVideoTracks()[0]?.getCapabilities?.() || {};
}
function setupCameraHardware() {
  let c = caps();
  cameraTorchOn = false;
  $("cameraZoomWrap").hidden = !(
    c.zoom &&
    Number.isFinite(c.zoom.min) &&
    Number.isFinite(c.zoom.max)
  );
  $("cameraTorch").hidden = !c.torch;
  $("cameraFocus").hidden = !c.focusMode?.includes?.("continuous");
  $("cameraHardware").hidden =
    $("cameraZoomWrap").hidden &&
    $("cameraTorch").hidden &&
    $("cameraFocus").hidden;
  if (!$("cameraZoomWrap").hidden) {
    let z = $("cameraZoom");
    z.min = c.zoom.min;
    z.max = c.zoom.max;
    z.step = c.zoom.step || 0.1;
    z.value = stream.getVideoTracks()[0].getSettings?.().zoom ?? c.zoom.min;
  }
}
async function cameraSetting(setting) {
  let t = stream?.getVideoTracks()[0];
  if (!t) return;
  try {
    await t.applyConstraints({ advanced: [setting] });
    cameraNote("Kameraeinstellung übernommen.");
  } catch (e) {
    cameraNote("Treiber unterstützt diese Einstellung nicht: " + e.message);
  }
}
$("cameraZoom").onchange = () =>
  cameraSetting({ zoom: Number($("cameraZoom").value) });
$("cameraTorch").onclick = () => {
  cameraTorchOn = !cameraTorchOn;
  cameraSetting({ torch: cameraTorchOn });
};
$("cameraFocus").onclick = () => cameraSetting({ focusMode: "continuous" });
$("cameraArm").onclick = () => armCamera(!autoCameraScan);
$("cameraBarcode").onclick = () => cameraScan(true);
let cameraPublishQueue = Promise.resolve();
function cameraPublish(img) {
  cameraPublishQueue = cameraPublishQueue.then(async () => {
    if (img && isUnboxingDraft()) return;
    try {
      await api("/api/creator/camera", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ photo: img }),
      });
      cameraNote(img ? "Foto an OBS gesendet." : "OBS-Foto ausgeblendet.");
    } catch (e) {
      cameraNote("OBS: " + e.message);
    }
  });
  return cameraPublishQueue;
}
$("cameraObsSend").onclick = () => {
  if (isUnboxingDraft()) cameraNote("Im Unboxing-Modus nur über „Jetzt in OBS zeigen“ freigeben.");
  else if (photo) cameraPublish(photo);
  else cameraNote("Zuerst ein Produktfoto aufnehmen.");
};
$("cameraObsClear").onclick = () => cameraPublish("");
async function cameraCapture(extra) {
  if (!stream || busy || saving || photoLoading) return;
  armCamera(false);
  scanController?.abort();
  photoLoading = true;
  saveState();
  try {
    let img = snapshot();
    if (extra) {
      let a = extraList();
      if (a.length >= 3) throw Error("Maximal drei Zusatzfotos.");
      a.push(img);
      $("extra_photos").value = JSON.stringify(a);
      renderExtras();
    } else {
      photo = img;
      showPhoto();
    }
    saveState();
    cameraNote(extra ? "Zusatzfoto aufgenommen." : "Produktfoto aufgenommen.");
    if (!isUnboxingDraft() && $("cameraObsAuto").checked) await cameraPublish(img);
    photoLoading = false;
    saveState();
    if (!extra && $("autoScan").checked)
      await task($("identify"), identifyPhoto);
  } catch (e) {
    cameraNote(e.message);
  } finally {
    photoLoading = false;
    saveState();
  }
}
$("cameraProduct").onclick = () => cameraCapture(false);
$("cameraExtra").onclick = () => cameraCapture(true);
$("liveScan").onclick = async () => {
  if (!cameraSupported()) {
    $("msg").textContent = "Live-Kamera benötigt localhost oder HTTPS.";
    return;
  }
  if (scanning || busy || saving || photoLoading) return;
  scanning = true;
  let run = ++cameraRun;
  try {
    let chosen = $("cameraSource").value;
    let constraints = chosen.startsWith("device:")
      ? { deviceId: { exact: chosen.slice(7) } }
      : chosen === "front"
        ? { facingMode: { exact: "user" } }
        : chosen === "back"
          ? { facingMode: { exact: "environment" } }
          : { facingMode: { ideal: "environment" } };
    Object.assign(constraints, {
      width: { ideal: 1920 },
      height: { ideal: 1080 },
    });
    let incoming = await navigator.mediaDevices.getUserMedia({
      video: constraints,
      audio: false,
    });
    if (run !== cameraRun) {
      incoming.getTracks().forEach((t) => t.stop());
      return;
    }
    stream = incoming;
    let v = $("cameraView");
    v.srcObject = stream;
    v.hidden = false;
    $("stopCamera").hidden = false;
    $("smartControls").hidden = false;
    await v.play();
    if (run !== cameraRun) return;
    await listCameras();
    if (run !== cameraRun) return;
    setupCameraHardware();
    armCamera(!$("barcode").value.trim());
    incoming.getVideoTracks()[0]?.addEventListener("ended", () => {
      if (run === cameraRun) {
        stopCamera();
        $("cameraInfo").textContent =
          "Kameraverbindung beendet. Quelle erneut öffnen.";
      }
    });
    while (scanning && run === cameraRun) {
      if (
        autoCameraScan &&
        !$("barcode").value.trim() &&
        !busy &&
        !saving &&
        !photoLoading
      )
        await cameraScan();
      await new Promise((r) => setTimeout(r, 650));
    }
  } catch (e) {
    if (run === cameraRun) {
      stopCamera();
      $("msg").textContent = cameraError(e);
      $("cameraInfo").textContent = cameraError(e);
    }
  }
};
refreshScannerState();
loadScannerAddress();
listCameras();
window.addEventListener("focus", loadScannerAddress);

["name", "franchise", "barcode"].forEach((k) =>
  $(k).addEventListener("input", () => {
    clearResearch();
    if (k === "barcode") {
      if (scanEvent && !currentScan())
        detachScan(scanEvent, "Barcode geändert – für OBS erneut scannen.");
      saveState();
    }
    if (saveFeedback) {
      saveFeedback = "";
      saveState();
    }
  }),
);
$("price").addEventListener("input", () => {
  $("price_basis").value = "unknown";
});
["name", "franchise", "category", "price"].forEach((key) => {
  $(key).addEventListener("input", () => scheduleScanUpdate());
  $(key).addEventListener("change", () => scheduleScanUpdate());
});
$("manualSearch").onclick = () => task($("manualSearch"), onlineResearch);
$("logout").onclick = async () => {
  try {
    if (
      (editing !== null || $("name").value.trim() || photo || barcodePhoto) &&
      !confirm("Ungespeicherter Entwurf geht verloren. Wirklich abmelden?")
    )
      return;
    await api("/api/logout", { method: "POST" });
    stopCamera();
    location.replace("/login");
  } catch (e) {
    $("msg").textContent = e.message;
  }
};
let serverPrivacy = { local: true, ean_online: false, locked: true };
let privacyRequest = 0;
let privacySaving = false;
function localModeEnabled() {
  return serverPrivacy.local;
}
function privacyFeedback(message, state) {
  const feedback = $("privacyFeedback");
  feedback.textContent = message;
  feedback.hidden = !message;
  feedback.dataset.state = state;
}
function showPrivacy(p, available = true) {
  serverPrivacy = p;
  $("localMode").checked = p.local;
  $("eanOnline").checked = p.ean_online;
  $("localMode").disabled = !available || p.locked;
  $("eanOnline").disabled = !available || p.locked || p.local;
  const status = available
    ? p.locked ? "Privatmodus durch Betreiber festgelegt" : p.local ? "Privatmodus aktiv" : "Online-Funktionen verfügbar"
    : "Status nicht verfügbar";
  $("privacyStatus").textContent = status;
  $("privacyStatus").dataset.state = available ? "ready" : "error";
  $("privacyBadge").textContent = status;
  $("aiStatusCheck").disabled = !available || p.local;
  $("aiStatus").textContent = p.local
    ? "Die Ollama-Verbindung wird im Privatmodus nicht abgefragt."
    : "Noch nicht geprüft.";
  $("aiHint").textContent = p.local
    ? "Privatmodus aktiv · EAN-Suche nur im Inventar."
    : (p.ean_online ? "EAN-Onlinesuche aktiviert. " : "EAN-Suche nur im Inventar. ")
      + "Webrecherche und konfigurierte Foto-KI verfügbar.";
}
async function loadPrivacy() {
  if (privacySaving) return;
  const request = ++privacyRequest;
  try {
    const state = await api("/api/config");
    if (request === privacyRequest) showPrivacy(state);
  } catch (e) {
    if (request !== privacyRequest) return;
    showPrivacy({ local: true, ean_online: false, locked: true }, false);
    privacyFeedback("Datenschutzeinstellungen nicht abrufbar. " + e.message, "error");
  }
}
async function savePrivacy() {
  ++privacyRequest;
  privacySaving = true;
  const local = $("localMode").checked;
  const ean_online = $("eanOnline").checked;
  $("localMode").disabled = $("eanOnline").disabled = true;
  privacyFeedback("Wird gespeichert …", "working");
  try {
    showPrivacy(await api("/api/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ local, ean_online }),
    }));
    privacyFeedback("Für diese Vault gespeichert.", "ready");
  } catch (e) {
    showPrivacy(serverPrivacy);
    privacyFeedback("Speichern fehlgeschlagen. " + e.message, "error");
  } finally {
    privacySaving = false;
  }
}
$("localMode").onchange = $("eanOnline").onchange = savePrivacy;
$("localMode").disabled = $("eanOnline").disabled = $("aiStatusCheck").disabled = true;
loadPrivacy();
for (const id of ["autoScan", "autoWeb", "seriesMode"]) {
  try {
    if (localStorage.getItem(id) !== null)
      $(id).checked = localStorage.getItem(id) === "true";
  } catch (e) {}
  $(id).onchange = () => {
    try {
      localStorage.setItem(id, String($(id).checked));
    } catch (e) {}
  };
}
if ("serviceWorker" in navigator && isSecureContext)
  navigator.serviceWorker.register("/sw.js").catch(() => {});

const defaultTheme = "Spectrum";
const themes = [
  [defaultTheme, "#f0f3fa", "#ffffff", "#2849dd", "#506078", "#dce3f0", "#f7f8fc", "#eef1fa"],
  ["Carbon Grün", "#0b1210", "#111b17", "#04e763", "#a3b6ad", "#2b3933", "#0c1511", "#18271f"],
  ["Studio Violett","#181724","#222133","#c5b2ff","#b7b3c9","#414054","#1b1a2a","#313047"],
  [
    "Toxic Vault",
    "#0b100e",
    "#171d1b",
    "#a4f94d",
    "#a0aaa4",
    "#35443a",
    "#0e1511",
    "#29342e",
  ],
  [
    "Cyberpunk",
    "#100c1e",
    "#211631",
    "#bb79ff",
    "#b2a1cb",
    "#4b3065",
    "#191022",
    "#38244e",
  ],
  [
    "Obsidian",
    "#101114",
    "#1c1e23",
    "#e5b970",
    "#a0a2ab",
    "#393a40",
    "#141519",
    "#303137",
  ],
  [
    "Arctic",
    "#0a1421",
    "#14263b",
    "#60d9ff",
    "#a6bbcf",
    "#294961",
    "#102033",
    "#203c54",
  ],
  [
    "Crimson",
    "#140b0d",
    "#28171b",
    "#ff7180",
    "#c8a4a8",
    "#522b33",
    "#1d1014",
    "#43252d",
  ],
  [
    "Minimal",
    "#111214",
    "#202226",
    "#e5e7eb",
    "#a1a1aa",
    "#3b3d42",
    "#17181b",
    "#32343a",
  ],
  [
    "Neon Tokyo",
    "#100d20",
    "#241830",
    "#ff80c8",
    "#c8b0d5",
    "#583b64",
    "#191124",
    "#392542",
  ],
  [
    "Nordic Frost",
    "#101a1c",
    "#1c2b30",
    "#a7e6d9",
    "#a4bec0",
    "#3d535a",
    "#152225",
    "#30434a",
  ],
  [
    "Solar Flare",
    "#1a110b",
    "#2d2017",
    "#ffab63",
    "#cbb5a5",
    "#624534",
    "#22170f",
    "#473121",
  ],
  [
    "Midnight Amethyst",
    "#100d18",
    "#211a30",
    "#c7b1ff",
    "#bcb0d2",
    "#51446a",
    "#181324",
    "#352947",
  ],
  [
    "Sakura Night",
    "#130f17",
    "#241b29",
    "#ff9fc6",
    "#d2b9cb",
    "#51394e",
    "#1c1420",
    "#3d2939",
  ],
  [
    "Emerald Matrix",
    "#061410",
    "#132920",
    "#65f5ac",
    "#a3c6b5",
    "#2a5141",
    "#0d2019",
    "#254435",
  ],
  [
    "Deep Ocean",
    "#07151d",
    "#142a38",
    "#68c9e8",
    "#a7bfce",
    "#315064",
    "#10212d",
    "#264354",
  ],
  [
    "Graphite Gold",
    "#141310",
    "#26241e",
    "#e7c77e",
    "#c5bca8",
    "#4d4738",
    "#1c1b16",
    "#3b372d",
  ],
  [
    "Blood Moon",
    "#180c13",
    "#301923",
    "#ff8a9e",
    "#d1aab8",
    "#623748",
    "#25121a",
    "#472533",
  ],
  [
    "Electric Violet",
    "#120b23",
    "#25173d",
    "#c5a1ff",
    "#c1addc",
    "#553b78",
    "#1b112e",
    "#392656",
  ],
  [
    "Aurora Borealis",
    "#091719",
    "#18302f",
    "#8cf0d9",
    "#a8c9c4",
    "#365b58",
    "#112524",
    "#294644",
  ],
  [
    "Copper Forge",
    "#1b110d",
    "#302018",
    "#ffb085",
    "#cfb7a8",
    "#634535",
    "#241811",
    "#483226",
  ],
];
function preference(k, d) {
  try {
    return localStorage.getItem(k) || d;
  } catch (e) {
    return d;
  }
}
function store(k, v) {
  try {
    localStorage.setItem(k, v);
  } catch (e) {}
}
function applyCreatorBg() {
  let enabled = $("creatorBg").checked;
  let v = Math.min(18, Math.max(3, Number($("creatorOpacity").value) || 8));
  $("creatorWatermark").hidden = !enabled;
  document.documentElement.dataset.creatorBg = enabled ? "on" : "off";
  document.documentElement.style.setProperty(
    "--creator-opacity",
    String(v / 100),
  );
  $("creatorOpacity").disabled = !enabled;
  let fit = $("creatorFit").value === "cover" ? "cover" : "contain";
  $("creatorFit").disabled = !enabled;
  document.documentElement.style.setProperty("--creator-fit", fit);
  store("lvCreatorFit", fit);
  $("creatorOpacityLabel").textContent = v + " %";
  store("lvCreatorBg", String(enabled));
  store("lvCreatorOpacity", String(v));
}
$("creatorBg").checked = preference("lvCreatorBg", "false") !== "false";
$("creatorOpacity").value = preference("lvCreatorOpacity", "8");
$("creatorFit").value =
  preference("lvCreatorFit", "contain") === "cover" ? "cover" : "contain";
$("creatorFit").onchange = applyCreatorBg;
$("creatorBg").onchange = applyCreatorBg;
$("creatorOpacity").oninput = applyCreatorBg;
applyCreatorBg();
function applyRgbBorders() {
  let enabled = $("rgbBorders").checked;
  let speed = $("rgbSpeed").value;
  if (!["16s", "9s", "4s"].includes(speed)) speed = "9s";
  document.documentElement.dataset.rgbBorders = enabled ? "on" : "off";
  document.documentElement.style.setProperty("--lv-rgb-duration", speed);
  $("rgbSpeed").disabled = !enabled;
  store("lvRgbBorders", String(enabled));
  store("lvRgbSpeed", speed);
}
$("rgbBorders").checked = preference("lvRgbBorders", "false") !== "false";
$("rgbSpeed").value = preference("lvRgbSpeed", "9s");
if (!$("rgbSpeed").value) $("rgbSpeed").value = "9s";
$("rgbBorders").onchange = applyRgbBorders;
$("rgbSpeed").onchange = applyRgbBorders;
applyRgbBorders();
function setTheme(name) {
  let t = themes.find((x) => x[0] === name) || themes[0];
  [
    "--bg",
    "--panel",
    "--green",
    "--muted",
    "--line",
    "--field",
    "--secondary",
  ].forEach((k, i) => document.documentElement.style.setProperty(k, t[i + 1]));
  document.documentElement.dataset.palette = t[0] === defaultTheme ? "light" : "dark";
  document.querySelector("meta[name=theme-color]").content = t[1];
  store("lvTheme", t[0]);
  if ($("accentColor")) {
    $("accentColor").value = t[3];
    $("bgColor").value = t[1];
    store("lvCustomColors", "");
  }
  $("themes").innerHTML = themes
    .map(
      (x, i) =>
        `<button type="button" aria-pressed="${x[0] === t[0]}" data-action="theme" data-index="${i}"><span class="swatch" style="background:${x[3]}"></span>${x[0]}</button>`,
    )
    .join("");
}
function setView(mode) {
  viewMode = mode === "list" ? "list" : "gallery";
  store("lvView", viewMode);
  $("listMode").setAttribute("aria-pressed", String(viewMode === "list"));
  $("galleryMode").setAttribute("aria-pressed", String(viewMode === "gallery"));
  render();
}
$("listMode").onclick = () => setView("list");
$("galleryMode").onclick = () => setView("gallery");
const storedColors = preference("lvCustomColors", "");
const savedTheme = preference("lvTheme", defaultTheme);
const useNewDefault = savedTheme === "Carbon Grün" && !storedColors
  && preference("lvSpectrumIntroduced", "") !== "true";
setTheme(useNewDefault ? defaultTheme : savedTheme);
store("lvSpectrumIntroduced", "true");
setView(preference("lvView", "list"));
function renderDetail() {
  let x = data.find((x) => x.id === detailId);
  if (!x) {
    $("detailDialog").close();
    return;
  }
  $("detailTrash").dataset.id = String(x.id);
  let content = $("detailContent");
  if (content.dataset.version === x.version) return;
  content.dataset.version = x.version;
  $("detailTitle").textContent = x.name;
  $("detailStock").textContent = x.in_stock
    ? "Als nicht vorhanden markieren"
    : x.status === "Wunschliste"
      ? "In Bestand übernehmen"
      : "Wieder im Bestand";
  let meta = [
    ["Franchise", x.franchise || "–"],
    ["Kategorie", x.category || "–"],
    ["Box-Monat", x.month],
    ["Anzahl", x.qty],
    ["Stückwert", x.price === null ? "Offen" : eur(x.price)],
    ["Status", x.status],
    ["Inventarbereich", x.inventory_group],
    ["Besitz", x.in_stock ? "Noch vorhanden" : "Nicht mehr vorhanden"],
    ["Barcode", x.barcode || "–"],
    ["Lagerort", x.location || "–"],
    ["Zustand", x.condition || "–"],
  ];
  content.innerHTML =
    (x.photo_key
      ? `<img class="detail-photo" src="/api/items/${x.id}/photo?v=${esc(x.photo_key)}" alt="Produktfoto" data-missing-image="text">`
      : "<p>Kein Produktfoto hinterlegt.</p>") +
    '<div class="detail-meta">' +
    meta
      .map(([k, v]) => `<div><small>${esc(k)}</small><b>${esc(v)}</b></div>`)
      .join("") +
    "</div>" +
    (x.extra_keys || [])
      .map(
        (k, i) =>
          `<img class="detail-photo" loading="lazy" src="/api/items/${x.id}/photo?slot=${i + 1}&amp;v=${esc(k)}" alt="Zusatzfoto ${i + 1}">`,
      )
      .join("") +
    (x.notes ? `<p class="notes">${esc(x.notes)}</p>` : "");
}
function openDetail(id) {
  detailId = id;
  $("detailContent").dataset.version = "";
  renderDetail();
  if (data.some((x) => x.id === id)) $("detailDialog").showModal();
}
$("detailStock").onclick = () => {
  if (detailId !== null) toggleStock(detailId);
};
$("detailClose").onclick = () => $("detailDialog").close();
$("detailDialog").addEventListener("close", () => (detailId = null));
$("detailEdit").onclick = () => {
  let id = detailId;
  $("detailDialog").close();
  if (id !== null) edit(id);
};
let lanState = null;
let lanBusy = false;
let lanRequest = 0;

function lanBridge() {
  const bridge = window.pywebview?.api;
  return typeof bridge?.lan_status === "function" ? bridge : null;
}

function renderLan() {
  const bridge = lanBridge();
  const addresses = lanState?.addresses || [];
  const current = lanState?.address || "";
  const url = lanState?.url || "";
  for (const prefix of ["connection", "obs"]) {
    $(prefix + "LanControls").hidden = !bridge;
    const select = $(prefix + "LanAddress");
    const selected = addresses.includes(select.value) ? select.value : current;
    select.innerHTML = addresses.map(address =>
      `<option value="${esc(address)}">${esc(address)}</option>`
    ).join("");
    if (addresses.includes(selected)) select.value = selected;
    $(prefix + "LanChoice").hidden = addresses.length < 2;
    select.disabled = lanBusy;
    $(prefix + "LanEnable").disabled = lanBusy || !addresses.length || (prefix === "obs" && !obsReady);
    $(prefix + "LanStatus").textContent = lanBusy
      ? "Windows-Netzwerk und Server werden eingerichtet …"
      : lanState?.warning || (url
        ? "Heimnetz aktiv · " + url
        : addresses.length ? "Bereit zum Verbinden." : "Keine private LAN-Adresse gefunden.");
  }
  $("obsStart").disabled = lanBusy || obsBusy || !obsReady;
  $("obsStop").disabled = lanBusy || obsBusy || !obsToken;
  $("connectionLanHint").hidden = Boolean(bridge);
  $("connectionLanEnable").hidden = Boolean(url) && !lanState?.manual && addresses.length < 2;
  $("connectionLanEnable").textContent = url ? "Netzwerkadresse übernehmen" : "Heimnetz verbinden";
  $("connectionLanDisable").hidden = !bridge || !url;
  $("connectionLanDisable").disabled = lanBusy;
  $("connectionLanLink").hidden = !url || lanBusy;
  $("lanPhoneUrl").value = url;
  const qr = $("lanPhoneQr");
  const qrUrl = url ? "/api/qr?address=" + encodeURIComponent(url) : "";
  if (qrUrl && qr.getAttribute("src") !== qrUrl) qr.src = qrUrl;
  if (!qrUrl) qr.removeAttribute("src");
}

async function refreshLan() {
  if (lanBusy) return;
  const request = ++lanRequest;
  try {
    const bridge = lanBridge();
    if (bridge) {
      const result = await bridge.lan_status();
      if (!result.ok) throw Error(result.error);
      if (request !== lanRequest) return;
      lanState = result;
    } else {
      const result = await api("/api/addresses");
      if (request !== lanRequest) return;
      lanState = { addresses: [], url: result.addresses[0] || "" };
    }
  } catch (error) {
    if (request !== lanRequest) return;
    lanState = { ...lanState, warning: error.message };
  }
  renderLan();
}

async function configureLan(prefix, enable = true) {
  if (lanBusy || !lanBridge()) return;
  if (busy || saving || photoLoading) {
    $(prefix + "LanStatus").textContent = "Erfassung läuft. Bitte kurz warten und erneut verbinden.";
    return;
  }
  ++lanRequest;
  lanBusy = true;
  const address = $(prefix + "LanAddress").value;
  renderLan();
  let connected = false;
  try {
    const bridge = lanBridge();
    const result = enable ? await bridge.lan_enable(address) : await bridge.lan_disable();
    if (!result.ok) throw Error(result.error);
    lanState = result;
    connected = enable && Boolean(result.url);
    if (prefix === "obs" && connected) $("obsAddress").value = result.url;
  } catch (error) {
    lanState = { ...lanState, warning: error.message };
  } finally {
    lanBusy = false;
    renderLan();
  }
  if (prefix === "obs" && connected && $("obsDialog").open)
    $("obsForm").requestSubmit();
}

$("obsLanEnable").onclick = () => configureLan("obs");
$("connectionLanEnable").onclick = () => configureLan("connection");
$("connectionLanDisable").onclick = () => configureLan("connection", false);
$("lanCopyAddress").onclick = async () => {
  const field = $("lanPhoneUrl");
  if (!field.value) return;
  try {
    await navigator.clipboard.writeText(field.value);
    $("connectionLanStatus").textContent = "Adresse kopiert.";
  } catch {
    field.select();
    $("connectionLanStatus").textContent = "Adresse markiert. Mit Strg+C kopieren.";
  }
};

function settingsPage(name) {
  if (typeof updateInstalling !== "undefined" && updateInstalling && name !== "maintenance") return;
  for (const b of document.querySelectorAll("[data-settings]")) {
    let active = b.dataset.settings === name;
    b.setAttribute("aria-pressed", String(active));
    $("settings-" + b.dataset.settings).hidden = !active;
  }
  $("settingsDialog").scrollTop = 0;
  if (name === "connections") {
    loadPrivacy();
    loadScannerAddress();
    refreshLan();
  }
  if (name === "maintenance") {
    refreshBackups();
    externalRefresh();
    return loadUpdateSettings();
  }
}
function openSettings(name = "design") {
  if (!$("settingsDialog").open) $("settingsDialog").showModal();
  settingsPage(name);
}
for (const b of document.querySelectorAll("[data-settings]"))
  b.onclick = () => settingsPage(b.dataset.settings);
$("copyTailscaleCommand").onclick = async () => {
  try {
    await navigator.clipboard.writeText("tailscale serve --bg 8765");
    $("remoteHelpStatus").textContent =
      "Befehl kopiert. Auf dem Vault-PC in PowerShell ausführen.";
  } catch (e) {
    $("remoteHelpStatus").textContent =
      "Kopieren nicht möglich. Befehl: tailscale serve --bg 8765";
  }
};
$("aiStatusCheck").onclick = async () => {
  const el = $("aiStatus");
  el.textContent = "Prüfe lokale Ollama-Verbindung …";
  try {
    const d = await api("/api/diagnostics");
    const x = d.checks.find((c) => c.name === "Ollama");
    el.textContent = x
      ? x.status === "ok"
        ? "Verbunden: " + x.detail
        : "Nicht bereit: " + x.detail
      : "Kein Ollama-Status verfügbar.";
  } catch (e) {
    el.textContent = "Prüfung fehlgeschlagen: " + e.message;
  }
};
$("settingsOpen").onclick = () => openSettings();
$("openPrivacySettings").onclick = () => openSettings("connections");
$("connectionsObs").onclick = () => {
  $("settingsDialog").close();
  $("obsSetup").click();
};
let updateVersion = "",
  updateWorking = false,
  updateInstalling = false,
  updatePollTimer = null,
  updateReadSerial = 0,
  updateDismissed = "";
const updateBridge = () => window.pywebview && window.pywebview.api;
function updateStatus(t) {
  $("updateState").textContent = t;
}
function updateResult(r) {
  if (!r || !r.ok) throw Error((r && r.error) || "Keine Antwort vom Updater");
  return r;
}
function updateLock(x) {
  updateWorking = x;
  for (let id of ["updateSave", "updateCheck", "updateInstall", "updateEnabled"])
    $(id).disabled = x;
  $("updateStartup").disabled = x || !$("updateEnabled").checked;
}
async function updateAction(fn) {
  if (updateWorking || !updateBridge()) return;
  clearTimeout(updatePollTimer);
  ++updateReadSerial;
  updateLock(true);
  try {
    await fn();
  } catch (e) {
    updateStatus("Update: " + e.message);
  } finally {
    updateLock(updateInstalling);
  }
}
function updateClear() {
  updateVersion = "";
  $("updateInstall").hidden = true;
  $("updateReleaseInfo").hidden = true;
  $("updateNotes").textContent = "";
  $("updateTargetVersion").textContent = "–";
  $("updateBanner").hidden = true;
  $("updateBadge").hidden = true;
  $("updateNavDot").hidden = true;
  $("updateProgressBox").hidden = true;
}
function scheduleUpdatePoll() {
  clearTimeout(updatePollTimer);
  updatePollTimer = setTimeout(async () => {
    if (updateWorking) return;
    await readUpdateSnapshot(false);
  }, 850);
}
function renderUpdateSnapshot(r, settings = false) {
  if (settings) {
    $("updateEnabled").checked = r.settings.enabled !== false;
    $("updateStartup").checked = r.settings.startup_check !== false;
    $("updateStartup").disabled = updateWorking || !$("updateEnabled").checked;
  }
  const current = r.current ? "v" + r.current : "–";
  $("updateCurrentVersion").textContent = current;
  $("updateLastCheck").textContent = r.last_checked ? "Letzte Prüfung: " + r.last_checked : "Noch nicht geprüft.";
  const chip = $("updateStatusChip");
  chip.dataset.state = r.status;
  chip.textContent = ({
    starting: "Startprüfung", checking: "Prüfung läuft", current: "Aktuell",
    available: "Update verfügbar", downloading: "Download läuft", disabled: "Deaktiviert", startup_disabled: "Manuell",
    idle: "Bereit", error: "Verbindung / Fehler", installing: "Installation",
  })[r.status] || "Bereit";
  clearTimeout(updatePollTimer);
  if (r.status === "available" || r.status === "downloading") {
    updateVersion = r.version;
    $("updateTargetVersion").textContent = "v" + r.version;
    $("updateNotes").textContent = r.notes || "Keine Release-Notizen vorhanden.";
    const size = r.size ? (r.size / 1048576).toFixed(1).replace(".", ",") + " MiB" : "";
    $("updateDownloadSize").textContent = size ? "Download: " + size : "";
    $("updateReleaseInfo").hidden = false;
    const downloading = r.status === "downloading";
    $("updateInstall").hidden = downloading;
    $("updateNavDot").hidden = false;
    $("updateProgressBox").hidden = !downloading;
    if (downloading) {
      const p = r.progress || {};
      if (p.total) $("updateProgressBar").value = 100 * p.done / p.total;
      else $("updateProgressBar").removeAttribute("value");
      $("updateProgressDetail").textContent = (p.phase || "Download") + " · " + (p.detail || "Update wird vorbereitet");
    }
    chip.textContent = r.downloaded ? "Installationsbereit" : chip.textContent;
    $("updateBadge").textContent = "Update v" + r.version + " verfügbar";
    $("updateBadge").hidden = false;
    $("updateBannerTitle").textContent = "LootVault v" + r.version + " ist verfügbar";
    $("updateBannerDetail").textContent = "Installiert: " + current + (size ? " · " + size : "") + (downloading ? " · Download läuft" : r.downloaded ? " · Heruntergeladen und geprüft" : " · Installation nach Bestätigung");
    $("updateBanner").hidden = updateDismissed === r.version;
    updateStatus(downloading ? "Update wird automatisch im Hintergrund heruntergeladen. Du kannst weiterarbeiten." : r.downloaded ? "Update heruntergeladen und geprüft. Installiere es, sobald deine Entwürfe gespeichert sind." : r.download_error ? "Vorabdownload fehlgeschlagen: " + r.download_error + " · Erneut prüfen oder manuell installieren." : "Neue Version verfügbar. Vor der Installation offene Entwürfe auf PC und Handy speichern.");
    if (downloading) scheduleUpdatePoll();
    return;
  }
  updateClear();
  if (r.status === "starting" || r.status === "checking") {
    updateStatus("GitHub wird im Hintergrund geprüft …");
    scheduleUpdatePoll();
  } else if (r.status === "current") {
    $("updateTargetVersion").textContent = current;
    updateStatus("Du hast bereits die aktuelle Version.");
  } else if (r.status === "disabled") {
    updateStatus("Online-Updates sind deaktiviert.");
  } else if (r.status === "startup_disabled") {
    updateStatus("Automatische Startprüfung deaktiviert. Manuell kannst du jederzeit prüfen.");
  } else if (r.status === "error") {
    updateStatus("Updateprüfung nicht möglich: " + (r.error || "Unbekannter Fehler") + " · LootVault bleibt nutzbar.");
  } else if (r.status === "installing") {
    updateStatus("Update wird vorbereitet. Bitte LootVault nicht beenden.");
  } else {
    updateStatus("Bereit. Nach Updates suchen.");
  }
}
async function readUpdateSnapshot(settings = true) {
  const bridge = updateBridge();
  if (!bridge || updateWorking) return;
  $("updateControls").hidden = false;
  const serial = ++updateReadSerial;
  try {
    const snapshot = updateResult(await bridge.update_snapshot());
    if (serial === updateReadSerial && !updateWorking)
      renderUpdateSnapshot(snapshot, settings);
  } catch (e) {
    if (serial === updateReadSerial && !updateWorking)
      updateStatus("Update: " + e.message);
  }
}
async function loadUpdateSettings() {
  await readUpdateSnapshot(true);
}
async function runUpdateCheck() {
  await updateAction(async () => {
    updateClear();
    updateStatus("GitHub wird geprüft …");
    $("updateStatusChip").textContent = "Prüfung läuft";
    renderUpdateSnapshot(updateResult(await updateBridge().update_check()));
  });
}
$("updateEnabled").onchange = () => {
  $("updateStartup").disabled = updateWorking || !$("updateEnabled").checked;
};
$("updateSave").onclick = () =>
  updateAction(async () => {
    const r = updateResult(await updateBridge().update_save({
      enabled: $("updateEnabled").checked,
      startup_check: $("updateStartup").checked,
      mode: "ask",
    }));
    renderUpdateSnapshot(r, true);
    updateStatus("Update-Einstellungen gespeichert. " + (r.settings.enabled && r.settings.startup_check ? "Startprüfung aktiv." : "Keine automatische Startprüfung."));
  });
$("updateCheck").onclick = runUpdateCheck;
function openUpdateCenter() {
  if ($("settingsDialog").open) $("settingsDialog").close();
  setScreen("updates");
}
$("updateBannerOpen").onclick = openUpdateCenter;
$("updateBadge").onclick = openUpdateCenter;
$("settingsUpdateLink").onclick = openUpdateCenter;
$("commandObs").onclick = () => $("obsSetup").click();
$("commandPrivacy").onclick = () => openSettings("connections");
$("updateBannerLater").onclick = () => {
  updateDismissed = updateVersion;
  $("updateBanner").hidden = true;
};
$("updateInstall").onclick = () =>
  updateAction(async () => {
    if (!updateVersion) return;
    if (busy || saving || photoLoading || lanBusy || backupBusy) {
      updateStatus("Es läuft noch eine Aktion. Bitte zuerst abschließen.");
      return;
    }
    if (
      !confirm(
        "Update installieren? Eine automatische Datensicherung ist Pflicht. Offene Entwürfe auf allen Geräten vorher speichern. LOOTVAULT wird beendet.",
      )
    )
      return;
    updateInstalling = true;
    $("settingsClose").disabled = true;
    $("backupGroup").inert = true;
    document.querySelector(".mast").inert = true;
    $("navCapture").disabled = true;
    $("updateBanner").hidden = true;
    $("settingsDialog").querySelector(".settings-tabs").inert = true;
    updateStatus("Download läuft …");
    let box = $("updateProgressBox"),
      bar = $("updateProgressBar"),
      detail = $("updateProgressDetail"),
      active = true,
      handedOff = false;
    box.hidden = false;
    bar.removeAttribute("value");
    detail.textContent = "Vorbereitung";
    async function poll() {
      if (!active) return;
      try {
        let p = await updateBridge().update_progress();
        if (!active) return;
        if (p && p.phase) {
          if (p.total) bar.value = (100 * p.done) / p.total;
          else bar.removeAttribute("value");
          detail.textContent =
            p.phase +
            " " +
            (p.total ? Math.round((100 * p.done) / p.total) + "% · " : "") +
            (p.detail || "");
        }
      } catch (e) {}
      if (active) setTimeout(poll, 150);
    }
    setTimeout(poll, 150);
    try {
      updateResult(await updateBridge().update_install(updateVersion));
      handedOff = true;
      $("updateInstall").hidden = true;
      $("updateBadge").hidden = true;
      $("updateNavDot").hidden = true;
      $("updateStatusChip").textContent = "Installation";
      $("updateStatusChip").dataset.state = "installing";
      updateStatus(
        "Download geprüft. LootVault wird beendet, im Hintergrund aktualisiert und automatisch neu gestartet.",
      );
      bar.removeAttribute("value");
      detail.textContent = "Installation und automatischer Neustart – bitte warten.";
    } catch (e) {
      box.hidden = true;
      throw e;
    } finally {
      active = false;
      if (!handedOff) {
        updateInstalling = false;
        $("settingsClose").disabled = false;
        $("backupGroup").inert = false;
        document.querySelector(".mast").inert = false;
        $("navCapture").disabled = false;
        $("settingsDialog").querySelector(".settings-tabs").inert = false;
      }
    }
  });
window.lootvaultUpdateOpen = async (run = false) => {
  openUpdateCenter();
  if (run && updateBridge()) await runUpdateCheck();
};
window.addEventListener("pywebviewready", loadUpdateSettings);
if (updateBridge()?.update_snapshot) loadUpdateSettings();
$("settingsDialog").addEventListener("cancel", (event) => {
  if (updateInstalling) event.preventDefault();
});
let creditsFromSettings = false;
function openCredits(fromSettings = false) {
  if (updateInstalling) return;
  creditsFromSettings = fromSettings;
  if ($("settingsDialog").open) $("settingsDialog").close();
  if (!$("creditsDialog").open) $("creditsDialog").showModal();
}
$("creditsOpen").onclick = () => openCredits();
$("settingsCreditsOpen").onclick = () => openCredits(true);
$("creditsClose").onclick = () => $("creditsDialog").close();
$("creditsDialog").addEventListener("close", () => {
  if (creditsFromSettings) {
    creditsFromSettings = false;
    openSettings(
      document.querySelector("[data-settings][aria-pressed=true]").dataset
        .settings,
    );
  }
});
$("settingsClose").onclick = () => {
  if (!updateInstalling) $("settingsDialog").close();
};

function customColors(a, b) {
  if (!/^#[0-9a-f]{6}$/i.test(a) || !/^#[0-9a-f]{6}$/i.test(b)) return;
  document.documentElement.style.setProperty("--green", a);
  document.documentElement.style.setProperty("--bg", b);
  $("accentColor").value = a;
  $("bgColor").value = b;
  store("lvCustomColors", JSON.stringify([a, b]));
}
try {
  if (storedColors) customColors(...JSON.parse(storedColors));
} catch (e) {}
$("applyColors").onclick = () =>
  customColors($("accentColor").value, $("bgColor").value);
$("resetColors").onclick = () => setTheme(preference("lvTheme", defaultTheme));
function extraList() {
  try {
    return JSON.parse($("extra_photos").value || "[]");
  } catch (e) {
    return [];
  }
}
function renderExtras() {
  let host = $("extraPreview");
  host.replaceChildren();
  extraList().forEach((src, i) => {
    let div = document.createElement("div"),
      img = document.createElement("img"),
      b = document.createElement("button");
    img.src = src;
    img.alt = "Zusatzfoto";
    b.type = "button";
    b.className = "secondary";
    b.textContent = "Entfernen";
    b.onclick = () => {
      if (busy || saving || photoLoading) return;
      let a = extraList();
      a.splice(i, 1);
      $("extra_photos").value = JSON.stringify(a);
      renderExtras();
    };
    div.append(img, b);
    host.append(div);
  });
}
$("extraFile").onchange = async () => {
  if (busy || saving || photoLoading) {
    $("extraFile").value = "";
    return;
  }
  photoLoading = true;
  saveState();
  try {
    let a = extraList();
    for (let f of Array.from($("extraFile").files).slice(0, 3 - a.length)) {
      a.push(await encodePhoto(f));
    }
    $("extra_photos").value = JSON.stringify(a);
    renderExtras();
  } catch (e) {
    $("msg").textContent = e.message;
  } finally {
    photoLoading = false;
    saveState();
    $("extraFile").value = "";
  }
};
function addCategory(c) {
  if (c && !cats.includes(c)) {
    cats.push(c);
    let old = $("category").value;
    $("category").innerHTML = opt(cats);
    $("category").value = old;
  }
}
let customCats = [];
try {
  customCats = JSON.parse(preference("lvCustomCats", "[]"));
} catch (e) {}
if (Array.isArray(customCats)) customCats.forEach(addCategory);
$("customCategory").onclick = () => {
  let c = prompt("Neue Kategorie")?.trim().slice(0, 100);
  if (!c) return;
  addCategory(c);
  $("category").value = c;
  scheduleScanUpdate();
  store("lvCustomCats", JSON.stringify(cats));
};
let knownIds = null;
const originalRender = render;
render = function () {
  for (let x of data) addCategory(x.category);
  originalRender();
  if (knownIds !== null && $("newNotice").checked) {
    let n = data.filter(
      (x) => !knownIds.has(x.id) && x.status !== "Wunschliste",
    );
    if (n.length) {
      $("noticeStatus").textContent =
        n.length + " neue Artikel: " + n.map((x) => x.name).join(", ");
      let toast = document.createElement("div");
      toast.textContent = "📦 " + n.length + " neue Artikel";
      toast.style.cssText =
        "position:fixed;bottom:15px;right:15px;z-index:2000;padding:14px;background:var(--panel);border:1px solid var(--green);border-radius:10px";
      document.body.append(toast);
      setTimeout(() => toast.remove(), 4000);
    }
  }
  knownIds = new Set(data.map((x) => x.id));
  if ($("toolsDialog").open) renderTools();
};
$("newNotice").checked = preference("lvNotice", "false") === "true";
$("newNotice").onchange = () =>
  store("lvNotice", String($("newNotice").checked));
function renderTools() {
  let all = data.filter((x) => x.status !== "Wunschliste"),
    active = all.filter((x) => x.in_stock),
    sum = (a) => a.reduce((n, x) => n + x.qty, 0),
    value = (a) => a.reduce((n, x) => n + x.qty * (x.price ?? 0), 0),
    months = [...new Set(all.map((x) => x.month))].sort().reverse();
  $("boxArchive").innerHTML =
    months
      .map((m) => {
        let a = all.filter((x) => x.month === m);
        return `<div class="tool-row"><div><b>${esc(m)}</b><small>${sum(a)} Stück · ${eur(value(a))} bekannter Boxenwert</small><progress aria-label="Bekannter Boxenwert" value="${value(a)}" max="${Math.max(1, ...months.map((k) => value(all.filter((x) => x.month === k))))}"></progress></div><button class="secondary" data-action="box" data-month="${esc(m)}">Öffnen</button></div>`;
      })
      .join("") || "<p>Noch keine Boxen.</p>";
  let f = Object.create(null);
  active.forEach((x) => {
    let k = x.franchise || "Unbekannt";
    f[k] = (f[k] || 0) + x.qty;
  });
  let top = [...active]
    .filter((x) => x.price !== null)
    .sort((a, b) => b.price - a.price)[0];
  $("collectionStats").innerHTML =
    `<p>Aktueller Bestand: <b>${sum(active)}</b> · ${eur(value(active))}</p><p>Durchschnittlicher bekannter Boxenwert: ${months.length ? eur(value(all) / months.length) : "–"}</p><p>Wertvollster Artikel: ${top ? esc(top.name) + " · " + eur(top.price) : "–"}</p><p>Franchises: ${
      Object.entries(f)
        .sort((a, b) => b[1] - a[1])
        .map(([k, v]) => esc(k) + " (" + v + ")")
        .join(" · ") || "–"
    }</p>`;
  let awards = [
    ["First Loot", sum(all), 1],
    ["Loot Goblin", sum(all), 50],
    ["The Collector", sum(all), 100],
    ["Rich in Loot", value(active), 1000],
    ["One Year of Loot", months.length, 12],
    ["Community Hero", sum(all.filter((x) => x.status === "Verschenkt")), 10],
  ];
  $("awards").innerHTML = awards
    .map(
      ([n, v, m]) =>
        `<div class="award ${v >= m ? "unlocked" : ""}">${v >= m ? "🏆" : "🔒"} ${esc(n)} · ${Math.min(v, m).toLocaleString("de-DE", { maximumFractionDigits: 2 })}/${m}<progress value="${Math.min(v, m)}" max="${m}"></progress></div>`,
    )
    .join("");
}
function renderBoxReview(month) {
  BoxReview.render(data, month, async (item, basis) => {
    try {
      await api("/api/items/" + item.id + "/price-basis", {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "If-Match": item.version },
        body: JSON.stringify({ basis }),
      });
      await load();
    } catch (error) {
      if (error.status === 409) await load().catch(() => {});
      throw error;
    }
  });
}
function filterBox(m) {
  if (updateInstalling) return;
  if ($("toolsDialog").open) $("toolsDialog").close();
  setScreen("boxes");
  renderBoxReview(m);
}
async function refreshTools() {
  let [trash, addresses] = await Promise.all([
    api("/api/trash"),
    api("/api/addresses"),
  ]);
  $("trashList").innerHTML =
    trash
      .map(
        (x) =>
          `<div class="tool-row"><span>${esc(x.name)} · ${x.qty} Stück</span><button class="secondary" data-action="recover" data-id="${x.id}">Wiederherstellen</button><button class="secondary" data-action="purge" data-id="${x.id}" data-version="${esc(x.version)}">Endgültig löschen</button></div>`,
      )
      .join("") || "<small>Papierkorb leer.</small>";
  $("addresses").innerHTML = opt([
    ...new Set([
      ...addresses.addresses,
      ...(secureScannerAddress ? [secureScannerAddress] : []),
    ]),
  ]);
  if (!$("qrAddress").value)
    $("qrAddress").value = addresses.addresses[0] || location.origin;
}
async function recoverItem(id) {
  try {
    await api("/api/trash/" + id + "/restore", { method: "POST" });
    await load();
    await refreshTools();
  } catch (e) {
    alert(e.message);
  }
}
$("collectionTools").onclick = () => {
  $("toolsDialog").showModal();
  renderTools();
  loadScannerAddress();
  refreshTools().catch((e) => alert(e.message));
};
$("toolsClose").onclick = () => $("toolsDialog").close();
let backupBusy = false,
  backupRequest = 0;
function backupStatus(t) {
  $("backupMessage").textContent = t;
}
function backupLock(v) {
  backupBusy = v;
  for (const id of ["createBackup", "backupRefresh", "restoreChoose"])
    $(id).disabled = v;
}
async function refreshBackups() {
  let req = ++backupRequest;
  try {
    let rows = await api("/api/backups");
    if (req !== backupRequest) return;
    $("backupList").innerHTML =
      rows
        .map(
          (x) =>
            `<div class="tool-row"><small>${x.name.startsWith("before-update-") ? "Vor Update · " : ""}${esc(x.name)} · ${Math.round(x.size / 1024)} KB</small><a class="btn secondary" href="/api/backups/${encodeURIComponent(x.name)}" download>JSON</a></div>`,
        )
        .join("") || "<small>Noch keine Backups.</small>";
  } catch (e) {
    if (req === backupRequest)
      backupStatus("Sicherungen konnten nicht geladen werden: " + e.message);
  }
}
$("backupRefresh").onclick = refreshBackups;
$("createBackup").onclick = async () => {
  if (backupBusy) return;
  backupLock(true);
  backupStatus("Sicherung wird erstellt …");
  try {
    let r = await api("/api/backups", { method: "POST" });
    await refreshBackups();
    backupStatus("Sicherung erstellt: " + r.name);
  } catch (e) {
    backupStatus("Sicherung fehlgeschlagen: " + e.message);
  } finally {
    backupLock(false);
  }
};
$("restoreChoose").onclick = () => {
  if (!backupBusy && !busy && !saving && !photoLoading)
    $("restoreFile").click();
  else backupStatus("Bitte laufende Vorgänge zuerst beenden.");
};
$("wishlistShow").onclick = () => {
  $("filterMonth").value = "";
  $("filterStock").value = "";
  $("filterGroup").value = "Wunschliste";
  $("filterStatus").value = "";
  $("search").value = "";
  $("toolsDialog").close();
  setScreen("inventory");
  resetCatalogPage();
};
$("wishAdd").onclick = () => {
  if (busy || saving || photoLoading) return;
  if (
    ($("name").value || editing !== null || photo) &&
    !confirm("Entwurf verwerfen?")
  )
    return;
  reset();
  $("status").value = "Wunschliste";
  $("inventory_group").value = "Wunschliste";
  $("in_stock").value = "0";
  $("toolsDialog").close();
  setScreen("capture");
  $("name").focus();
};
$("makeQR").onclick = async () => {
  let img = $("qrImage");
  img.hidden = true;
  try {
    let r = await fetch(
      "/api/qr?address=" + encodeURIComponent($("qrAddress").value),
    );
    if (!r.ok) {
      let e = await r.json();
      throw Error(e.detail || "QR fehlgeschlagen");
    }
    if (img.dataset.url) URL.revokeObjectURL(img.dataset.url);
    img.src = img.dataset.url = URL.createObjectURL(await r.blob());
    img.hidden = false;
    $("qrMessage").textContent = "Mit iPhone-Kamera scannen.";
  } catch (e) {
    $("qrMessage").textContent = e.message;
  }
};
$("printBtn").onclick = async () => {
  let host = $("catalogPrint");
  host.innerHTML =
    "<h1>LOOTVAULT – Sammlung</h1>" +
    data
      .filter((x) => x.in_stock)
      .map(
        (x) =>
          `<article>${x.photo_key ? `<img src="/api/items/${x.id}/photo?thumb=true" alt="">` : ""}<div><b>${esc(x.name)}</b><p>${esc(x.franchise)} · ${esc(x.category)} · ${x.qty} Stück</p><small>${x.price === null ? "Wert offen" : eur(x.price * x.qty)} · ${esc(x.location)}</small></div></article>`,
      )
      .join("");
  await Promise.all(
    [...host.querySelectorAll("img")].map((i) => i.decode().catch(() => {})),
  );
  $("toolsDialog").close();
  window.print();
};
const obsStorageKey = "lootvault.obsSetup";
let obsToken = "";
let obsBusy = false;
let obsReady = false;

function obsOrigin() {
  const address = $("obsAddress").value.trim();
  const url = new URL(address || location.origin);
  if (
    !["http:", "https:"].includes(url.protocol) ||
    url.username ||
    url.password ||
    url.pathname !== "/" ||
    url.search ||
    url.hash
  ) {
    throw Error(
      "Bitte eine HTTP- oder HTTPS-Adresse ohne Pfad oder Zugangsdaten eingeben.",
    );
  }
  return url.origin;
}

function obsAppearance(
  url,
  accent = $("obsAccent").value,
  seconds = $("obsSeconds").value,
) {
  url.searchParams.set("accent", accent);
  url.searchParams.set("seconds", seconds);
  return url.href;
}

function refreshObsPreview() {
  const url = new URL("/api/creator/preview", location.origin);
  const source = obsAppearance(
    url,
    $("obsAccent").value,
    $("obsSeconds").checkValidity() ? $("obsSeconds").value : "0",
  );
  const preview = $("obsPreview");
  if (preview.src === source)
    preview.contentWindow.postMessage(
      "lootvault-preview-replay",
      location.origin,
    );
  else preview.src = source;
}

function renderObs() {
  const active = Boolean(obsToken);
  $("obsStart").textContent = active
    ? "Einstellungen speichern"
    : "Übertragung aktivieren";
  $("obsStart").disabled = lanBusy || obsBusy || !obsReady;
  $("obsStop").disabled = lanBusy || obsBusy || !active;
  $("obsCopy").disabled = obsBusy || !active;
  $("obsCameraCopy").disabled = obsBusy || !active;
  $("obsHideScan").disabled = obsBusy || !active;
  if (active) return;
  $("obsLink").value = "";
  $("obsCameraLink").value = "";
}

function setObsLinks(origin, appearance = {}) {
  if (!obsToken) return;
  const url = new URL("/overlay/" + encodeURIComponent(obsToken), origin);
  $("obsLink").value = obsAppearance(
    url,
    appearance.accent,
    appearance.seconds,
  );
  $("obsCameraLink").value = url.origin + url.pathname + "/camera";
}

$("obsSetup").onclick = async () => {
  if (obsBusy) return;
  let settings = {};
  try {
    settings = JSON.parse(localStorage.getItem(obsStorageKey)) || {};
  } catch {}
  $("obsAddress").value = settings.address || "";
  $("obsAccent").value = /^#[0-9a-f]{6}$/i.test(settings.accent || "")
    ? settings.accent
    : "#a4f94d";
  $("obsSeconds").value =
    Number.isInteger(settings.seconds) &&
    settings.seconds >= 0 &&
    settings.seconds <= 300
      ? settings.seconds
      : 15;
  obsToken = "";
  obsReady = false;
  obsBusy = true;
  renderObs();
  $("obsStatus").textContent = "Übertragungsstatus wird geladen …";
  $("obsDialog").showModal();
  refreshObsPreview();
  try {
    const state = await api("/api/creator/status");
    const origin = obsOrigin();
    obsToken = state.token;
    setObsLinks(origin);
    obsReady = true;
    $("obsStatus").textContent = obsToken
      ? "Übertragung aktiv."
      : "Übertragung deaktiviert.";
  } catch (error) {
    $("obsStatus").textContent = error.message;
  } finally {
    obsBusy = false;
    renderObs();
    refreshLan();
  }
};

$("obsClose").onclick = () => $("obsDialog").close();
$("obsDialog").addEventListener("close", () => {
  $("obsPreview").src = "about:blank";
});
$("obsReplay").onclick = refreshObsPreview;
$("obsAccent").oninput = refreshObsPreview;
$("obsSeconds").onchange = refreshObsPreview;
$("obsAddress").oninput = () => $("obsAddress").setCustomValidity("");
$("obsForm").onsubmit = async (event) => {
  event.preventDefault();
  if (!obsReady || obsBusy || lanBusy) return;
  let origin;
  try {
    origin = obsOrigin();
  } catch {
    $("obsAddress").setCustomValidity(
      "Bitte eine gültige HTTP- oder HTTPS-Adresse ohne Pfad eingeben.",
    );
    $("obsAddress").reportValidity();
    return;
  }
  const appearance = {
    address: $("obsAddress").value.trim() ? origin : "",
    accent: $("obsAccent").value,
    seconds: Number($("obsSeconds").value),
  };
  obsBusy = true;
  renderObs();
  try {
    const state = await api("/api/creator/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    obsToken = state.token;
    setObsLinks(origin, appearance);
    try {
      localStorage.setItem(obsStorageKey, JSON.stringify(appearance));
      $("obsStatus").textContent =
        "Einstellungen gespeichert. Die Browserquellen-Links sind bereit.";
    } catch {
      $("obsStatus").textContent =
        "Links sind bereit. Dieser Browser konnte Adresse und Darstellung nicht speichern.";
    }
  } catch (error) {
    $("obsStatus").textContent = error.message;
  } finally {
    obsBusy = false;
    renderObs();
  }
};

$("obsStop").onclick = async () => {
  if (obsBusy || lanBusy) return;
  obsBusy = true;
  renderObs();
  try {
    await api("/api/creator/stop", { method: "POST" });
    obsToken = "";
    detachScan();
    saveState();
    $("obsStatus").textContent =
      "Übertragung deaktiviert. Die bisherigen Links sind ungültig.";
  } catch (error) {
    $("obsStatus").textContent = error.message;
  } finally {
    obsBusy = false;
    renderObs();
  }
};

$("obsHideScan").onclick = async () => {
  if (obsBusy || !obsToken) return;
  obsBusy = true;
  renderObs();
  try {
    await clearScanOverlay();
    $("obsStatus").textContent = "Aktueller Scan ausgeblendet. Der Link bleibt gültig.";
  } catch (error) {
    $("obsStatus").textContent = error.message;
  } finally {
    obsBusy = false;
    renderObs();
    saveState();
  }
};
async function copyObsLink(id) {
  const field = $(id);
  if (!field.value) return;
  try {
    await navigator.clipboard.writeText(field.value);
    $("obsStatus").textContent = "Browserquellen-Link kopiert.";
  } catch {
    field.focus();
    field.select();
    $("obsStatus").textContent = "Link markiert. Mit Strg+C kopieren.";
  }
}
$("obsCopy").onclick = () => copyObsLink("obsLink");
$("obsCameraCopy").onclick = () => copyObsLink("obsCameraLink");

syncState(
  "waiting",
  liveSyncEnabled
    ? "Verbindung wird geprüft …"
    : "Pausiert · Bestand wird geladen …",
);
load().catch((e) => {
  syncState(
    "offline",
    liveSyncEnabled
      ? "Verbindung unterbrochen"
      : "Bestand nicht erreichbar · Live-Sync aus",
  );
  $("msg").textContent = e.message;
});
setInterval(() => sync(), 30000);
window.addEventListener("focus", () => sync());
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) sync();
});
document.addEventListener("change", (e) => {
  const field = e.target.closest("[data-update-group]");
  if (field) changeGroup(Number(field.dataset.updateGroup), field.value, field);
});
document.addEventListener(
  "error",
  (e) => {
    const img = e.target;
    if (img.dataset?.missingImage === "remove") img.remove();
    if (img.dataset?.missingImage === "text")
      img.replaceWith(document.createTextNode("Produktfoto nicht lesbar"));
  },
  true,
);
// Tilt only the clipped image surface. No tracker layer can intercept controls.
$("list").addEventListener("pointermove", event => {
  const art = event.target.closest(".lv-cyber-art");
  if (!art || event.pointerType === "touch" || !matchMedia("(hover:hover) and (pointer:fine) and (prefers-reduced-motion:no-preference)").matches) return;
  const r = art.getBoundingClientRect();
  art.style.setProperty("--lv-tilt-x", ((.5 - (event.clientY-r.top)/r.height)*20) + "deg");
  art.style.setProperty("--lv-tilt-y", (((event.clientX-r.left)/r.width-.5)*16) + "deg");
});
$("list").addEventListener("pointerout", event => {
  const art = event.target.closest(".lv-cyber-art");
  if (art && !art.contains(event.relatedTarget)) {
    art.style.removeProperty("--lv-tilt-x");
    art.style.removeProperty("--lv-tilt-y");
  }
});
document.addEventListener("click", async (e) => {
  const button = e.target.closest(
    "[data-action],[data-shortcut],[data-screen-link]",
  );
  if (!button) return;
  const { action, id, version, index, month, shortcut, screenLink } =
    button.dataset;
  if (screenLink) {
    setScreen(screenLink);
    if (screenLink === "capture" && !updateInstalling) $(unboxing?.enabled() ? "barcode" : "name").focus();
    return;
  }
  if (shortcut) {
    if (updateInstalling) return;
    setScreen(shortcut === "all" ? "inventory" : shortcut);
    for (const k of [
      "filterStatus",
      "filterGroup",
      "filterStock",
      "filterMonth",
      "search",
    ])
      $(k).value = "";
    if (shortcut === "giveaways") {
      $("filterGroup").value = "Giveaway";
      $("filterStock").value = "1";
    }
    if (shortcut === "wishlist") $("filterGroup").value = "Wunschliste";
    resetCatalogPage();
    return;
  }
  if (action === "theme") return setTheme(themes[Number(index)][0]);
  if (action === "box") return filterBox(month);
  const n = Number(id);
  if (!Number.isSafeInteger(n) || n < 1) return;
  const actions = {
    detail: openDetail,
    edit: edit,
    stock: toggleStock,
    trash: del,
    recover: recoverItem,
  };
  if (action in actions) return actions[action](n);
  if (
    action === "purge" &&
    confirm("Diesen Artikel samt Fotos endgültig aus dem Papierkorb löschen?")
  ) {
    try {
      await api("/api/trash/" + n, {
        method: "DELETE",
        headers: { "If-Match": version },
      });
      await refreshTools();
    } catch (error) {
      alert(error.message);
    }
  }
});

document.querySelectorAll("[data-group-tab]").forEach(tab => {
  tab.addEventListener("click", () => {
    $("filterGroup").value = tab.dataset.groupTab;
    resetCatalogPage();
  });
});
$("detailTrash").addEventListener("click", async () => {
  const id = Number($("detailTrash").dataset.id);
  if (Number.isSafeInteger(id)) await del(id);
});
document.addEventListener("click", event => {
  for (const menu of document.querySelectorAll(".account-menu[open], .filter-menu[open], .catalog-actions[open]")) {
    if (!menu.contains(event.target)) menu.open = false;
  }
});
setScreen("dashboard");

document.addEventListener("keydown", event => {
  if (event.key !== "/" || event.ctrlKey || event.altKey || event.metaKey ||
      event.target.closest("input, textarea, select, [contenteditable]") ||
      $("screen-inventory").hidden || document.querySelector("dialog[open]")) return;
  event.preventDefault();
  $("search").focus();
});

window.addEventListener("pywebviewready", () => {
  if ($("obsDialog").open || ($("settingsDialog").open && !$("settings-connections").hidden))
    refreshLan();
});

// Account name is a display-only profile, not a new authentication credential.
function showAccountName(name) {
  $("accountName").textContent = name;
  $("accountLabel").textContent = name;
  $("accountLabel").title = name;
}
async function refreshAccountName() {
  try { showAccountName((await api("/api/account")).display_name); }
  catch (error) { console.warn("Kontoname konnte nicht geladen werden.", error); }
}
$("accountRename").onclick = async () => {
  const name = prompt("Anzeigename des lokalen Vault-Kontos (max. 48 Zeichen)", $("accountName").textContent);
  if (name === null) return;
  const display_name = name.trim();
  if (!display_name || display_name.length > 48) { alert("Bitte 1 bis 48 Zeichen eingeben."); return; }
  try {
    showAccountName((await api("/api/account", {method:"PUT", headers:{"Content-Type":"application/json"}, body:JSON.stringify({display_name})})).display_name);
  } catch (error) { alert(error.message); }
};
refreshAccountName();

// Native modal backdrops receive events on the dialog itself. Both endpoints
// must be outside its rectangle, so drag/select and interior clicks stay safe.
for (const modal of document.querySelectorAll("dialog.dialog")) {
  let backdropDown = false;
  const outside = event => {
    const r = modal.getBoundingClientRect();
    return event.target === modal && (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom);
  };
  modal.addEventListener("pointerdown", event => { backdropDown = outside(event); });
  modal.addEventListener("pointercancel", () => { backdropDown = false; });
  modal.addEventListener("click", event => {
    const dismiss = backdropDown && outside(event);
    backdropDown = false;
    if (!dismiss || updateInstalling || updateWorking || backupBusy || lanBusy || obsBusy || busy || saving || photoLoading || selectionBusy) return;
    if (modal.id === "editDialog") { cancelEdit(); return; }
    if (modal.id === "creditsDialog") creditsFromSettings = false;
    modal.close();
  });
}

function renderSelection() {
  const boxes = [...document.querySelectorAll("[data-select-item]")];
  for (const box of boxes) {
    box.checked = selectedItems.has(Number(box.dataset.selectItem));
    box.disabled = selectionBusy;
    box.closest(".entry").classList.toggle("is-selected", box.checked);
  }
  const count = boxes.filter(box => box.checked).length;
  $("selectPage").checked = boxes.length > 0 && count === boxes.length;
  $("selectPage").indeterminate = count > 0 && count < boxes.length;
  $("selectPage").disabled = selectionBusy || !boxes.length;
  $("selectionCount").textContent = selectedItems.size + " markiert";
  $("selectionActions").hidden = !selectedItems.size;
  for (const id of ["bulkGroup","bulkApply","selectionClear"]) $(id).disabled = selectionBusy;
}
document.addEventListener("change", event => {
  const box = event.target.closest("[data-select-item]");
  if (!box || selectionBusy) return;
  const id = Number(box.dataset.selectItem);
  if (box.checked) selectedItems.add(id); else selectedItems.delete(id);
  renderSelection();
});
$("selectPage").onchange = event => {
  for (const box of document.querySelectorAll("[data-select-item]")) {
    const id = Number(box.dataset.selectItem);
    if (event.target.checked) selectedItems.add(id); else selectedItems.delete(id);
  }
  renderSelection();
};
$("selectionClear").onclick = () => { selectedItems.clear(); $("selectionStatus").textContent = ""; renderSelection(); };
$("bulkApply").onclick = async () => {
  const group = $("bulkGroup").value;
  if (selectionBusy || !inventoryGroups.includes(group) || !selectedItems.size) return;
  const targets = data.filter(item => selectedItems.has(item.id));
  if (!confirm(targets.length + " markierte Artikel in „" + group + "“ verschieben?")) return;
  selectionBusy = true;
  renderSelection();
  let done = 0, failed = 0;
  try {
    for (const item of targets) {
      if (editing === item.id || groupPending.has(item.id) || stockPending.has(item.id)) { failed++; continue; }
      try {
        if (item.inventory_group !== group) await api("/api/items/" + item.id + "/group", {
          method:"PATCH", headers:{"Content-Type":"application/json","If-Match":item.version},
          body:JSON.stringify({inventory_group:group})
        });
        selectedItems.delete(item.id);
        done++;
      } catch (error) { failed++; }
    }
    await load();
  } catch (error) {
    $("selectionStatus").textContent = "Abgleich fehlgeschlagen – bitte erneut synchronisieren.";
  } finally {
    selectionBusy = false;
    $("selectionStatus").textContent = done + " zugeordnet" + (failed ? " · " + failed + " nicht geändert (weiter markiert)" : "");
    renderSelection();
  }
};

// The queue stays on this browser. OBS only receives a separate explicit snapshot.
if (window.createLootVaultUnboxing) {
  unboxing = window.createLootVaultUnboxing({
    locked: unboxingLocked,
    editing: () => editing !== null,
    hasDraft: () => !!($("barcode").value.trim() || unboxingDetailsStarted()),
    hasDetails: unboxingDetailsStarted,
    defer: deferUnboxingDraft,
    reveal: revealUnboxingDraft,
    modeChanged: (enabled) => {
      if ($("barcode").value.trim() || unboxingDetailsStarted()) privateUnboxingDraft = true;
      detachScan();
      $("scanOverlayStatus").textContent = enabled
        ? "OBS · Unboxing wartet auf deine Freigabe."
        : privateUnboxingDraft
          ? "OBS · Dieser Entwurf bleibt privat. Neue Entwürfe nutzen wieder die Automatik."
          : "OBS · Automatik wartet auf den nächsten Scan.";
      saveState();
    },
    prepareResume: () => {
      if (($("barcode").value.trim() || unboxingDetailsStarted()) &&
          !confirm("Ungespeicherten Entwurf verwerfen und den zurückgelegten Barcode öffnen?")) return false;
      reset();
      privateUnboxingDraft = true;
      return true;
    },
  });
  if (unboxing.enabled()) $("scanOverlayStatus").textContent = "OBS · Unboxing wartet auf deine Freigabe.";
  saveState();
}

/* Private Giveaway pool workflow. Never creates or alters an OBS event. */
(() => {
  const panel = document.querySelector("#giveawayPanel");
  if (!panel) return;
  const byId = (id) => document.getElementById(id);
  const status = byId("giveawayState");
  const endpoint = "/api/giveaway-history";
  const lists = {
    available: byId("giveawayAvailable"),
    reserved: byId("giveawayReserved"),
    sent: byId("giveawaySent"),
  };
  const labels = {
    reserve: "Position reservieren",
    release: "Reservierung aufheben",
    send: "Als verschickt markieren",
  };
  const dates = new Intl.DateTimeFormat("de-DE", { dateStyle: "medium", timeStyle: "short" });
  let revision = 0, pending = false;
  function element(tag, text, css) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (css) node.className = css;
    return node;
  }
  function row(item, phase) {
    const wrapper = element("div", "", "tool-row");
    const info = element("span", "", "command-item-name");
    info.append(element("strong", item.name));
    const box = "Box " + item.month + " · " + item.qty.toLocaleString("de-DE") + " Stück";
    const when = phase === "sent" ? " · Verschickt: " + dates.format(item.sent_at * 1000)
      : phase === "reserved" ? " · Reserviert: " + dates.format(item.reserved_at * 1000) : "";
    info.append(element("small", box + when));
    if (phase === "reserved" && !item.can_send) {
      info.append(element("small", "Bestand geändert. Bitte Reservierung prüfen oder aufheben."));
    }
    const actions = element("span", "", "form-secondary-actions");
    let names = [];
    if (phase === "available") names = ["reserve"];
    if (phase === "reserved") names = item.can_send ? ["send", "release"] : ["release"];
    for (const action of names) {
      const button = element("button", labels[action], "secondary");
      button.type = "button";
      button.addEventListener("click", () => change(item, action));
      actions.append(button);
    }
    if (!names.length) {
      const detail = element("button", "Artikelakte öffnen", "secondary");
      detail.type = "button";
      detail.dataset.action = "detail";
      detail.dataset.id = item.id;
      actions.append(detail);
    }
    wrapper.append(info, actions);
    return wrapper;
  }
  function render(result) {
    const groups = {
      available: result.available,
      reserved: result.history.filter(item => item.sent_at === null),
      sent: result.history.filter(item => item.sent_at !== null),
    };
    const empty = {
      available: "Keine freie Position im Giveaway-Pool.",
      reserved: "Noch keine Position reserviert.",
      sent: "Noch nichts als verschickt markiert.",
    };
    for (const [phase, items] of Object.entries(groups)) {
      const fragment = document.createDocumentFragment();
      for (const item of items) fragment.append(row(item, phase));
      if (!items.length) fragment.append(element("p", empty[phase], "command-empty"));
      lists[phase].replaceChildren(fragment);
    }
  }
  async function refresh(preserveStatus = false) {
    if (panel.hidden || pending) return;
    const generation = ++revision;
    if (!preserveStatus) status.textContent = "Giveaway-Verlauf wird geladen …";
    try {
      const result = await api(endpoint, { cache: "no-store" });
      if (generation !== revision || panel.hidden) return;
      render(result);
      if (!preserveStatus) status.textContent = "";
    } catch (error) {
      if (generation === revision) status.textContent = error.message;
    }
  }
  async function change(item, action) {
    if (pending) return;
    if (action === "send" && !confirm(
      item.name + " (" + item.qty.toLocaleString("de-DE") + " Stück) als verschickt markieren? " +
      "Die Position wird im Inventar als nicht mehr vorhanden geführt.",
    )) return;
    pending = true;
    ++revision;
    const buttons = [...panel.querySelectorAll("button")];
    buttons.forEach(button => button.disabled = true);
    status.textContent = "Änderung wird gespeichert …";
    try {
      await api(endpoint + "/" + item.id, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "If-Match": item.version },
        body: JSON.stringify({ action }),
      });
      status.textContent = {
        reserve: "Position reserviert.",
        release: "Reservierung aufgehoben.",
        send: "Position als verschickt markiert.",
      }[action];
      try { await load(); }
      catch { status.textContent += " Inventar-Abgleich fehlgeschlagen."; }
    } catch (error) {
      status.textContent = error.message;
    } finally {
      pending = false;
      buttons.forEach(button => button.disabled = false);
      await refresh(true);
    }
  }
  window.giveawayHistory = {
    show(visible) {
      if (!visible) ++revision;
      panel.hidden = !visible;
      if (visible) refresh();
    },
    refresh() { refresh(true); },
  };
})();
