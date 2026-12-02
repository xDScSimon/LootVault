const $ = (id) => document.getElementById(id);
const url = location.pathname;
const eur = (n) =>
  n.toLocaleString("de-DE", { style: "currency", currency: "EUR" });
const params = new URLSearchParams(location.search);
const accent = params.get("accent");
const seconds = params.get("seconds");
const duration = seconds === null ? 15 : Math.min(300, Math.max(0, Number(seconds) || 0));
const card = $("card");
const photo = $("photo");
if (/^#[0-9a-f]{6}$/i.test(accent || ""))
  card.style.setProperty("--accent", accent);

let last = "", photoSource = "", timer;
function hide() {
  clearTimeout(timer);
  card.hidden = true;
  photo.hidden = true;
  photo.removeAttribute("src");
  photoSource = "";
}
function showItem(item, age, source) {
  if (duration && age >= duration) {
    hide();
    return;
  }
  $("name").textContent = item.name || "Artikel erkannt · Name offen";
  const meta = [item.franchise, item.category !== "Sonstiges" ? item.category : ""]
    .filter(Boolean).join(" · ");
  $("meta").textContent = meta;
  $("meta").hidden = !meta;
  $("price").hidden = item.price === null;
  $("price").textContent = item.price === null ? "" : eur(item.price);
  $("code").textContent = "EAN " + item.barcode;
  if (source !== photoSource) {
    photo.hidden = true;
    photoSource = source;
    if (source) photo.src = source;
    else photo.removeAttribute("src");
  }
  if (item.id !== last || card.hidden) {
    card.hidden = false;
    card.classList.remove("pop");
    void card.offsetWidth;
    card.classList.add("pop");
  }
  last = item.id;
  clearTimeout(timer);
  if (duration)
    timer = setTimeout(hide, Math.max(0, (duration - age) * 1000));
}
photo.addEventListener("load", () => {
  photo.hidden = !photoSource || !photo.naturalWidth || card.hidden;
});
photo.addEventListener("error", () => {
  photo.hidden = true;
  photoSource = "";
});
async function tick() {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 4000);
  try {
    const response = await fetch(url + "/current", {
      cache: "no-store",
      signal: controller.signal,
    });
    if (!response.ok) throw Error();
    const result = await response.json();
    if (!result.item) {
      hide();
      last = "";
    } else {
      const item = result.item;
      showItem(item, result.age,
        item.photo ? url + "/photo?v=" + encodeURIComponent(item.photo_key) : "");
    }
  } catch {
    hide();
  } finally {
    clearTimeout(timeout);
    setTimeout(tick, 750);
  }
}
if (url === "/api/creator/preview") {
  const replay = () =>
    showItem({ id: "preview", name: "Beispielartikel", price: 19.9, franchise: "Beispiel-Franchise", category: "Figur", barcode: "1234567890123" }, 0, "");
  window.addEventListener("message", (event) => {
    if (
      event.origin === location.origin &&
      event.source === parent &&
      event.data === "lootvault-preview-replay"
    ) {
      last = "";
      replay();
    }
  });
  replay();
} else {
  tick();
}
