const $ = (id) => document.getElementById(id);
const url = location.pathname;
const eur = (n) =>
  n.toLocaleString("de-DE", { style: "currency", currency: "EUR" });
const params = new URLSearchParams(location.search);
const accent = params.get("accent");
const duration = Math.min(300, Math.max(0, Number(params.get("seconds")) || 0));
const card = $("card");
if (/^#[0-9a-f]{6}$/i.test(accent || ""))
  card.style.setProperty("--accent", accent);

let timer;
function showItem(item, total, photoSource) {
  card.hidden = false;
  $("name").textContent = item.name;
  $("price").textContent = item.price === null ? "Wert offen" : eur(item.price);
  $("total").textContent = "Boxenwert: " + eur(total);
  $("photo").hidden = !photoSource;
  if (photoSource) $("photo").src = photoSource;
  else $("photo").removeAttribute("src");
  card.classList.remove("pop");
  void card.offsetWidth;
  card.classList.add("pop");
  clearTimeout(timer);
  if (duration)
    timer = setTimeout(() => {
      card.hidden = true;
    }, duration * 1000);
}

let last = "";
let changedAt = 0;
async function tick() {
  try {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 4000);
    let result;
    try {
      const response = await fetch(url + "/current", {
        cache: "no-store",
        signal: controller.signal,
      });
      if (!response.ok) throw Error();
      result = await response.json();
    } finally {
      clearTimeout(timeout);
    }
    const item = result.item;
    if (!item) {
      card.hidden = true;
      last = "";
      return;
    }
    const key = result.month + ":" + item.id + ":" + item.photo_key;
    if (key !== last) {
      last = key;
      changedAt = Date.now();
      showItem(
        item,
        result.total,
        item.photo
          ? url + "/photo?v=" + encodeURIComponent(item.photo_key)
          : "",
      );
    } else {
      $("name").textContent = item.name;
      $("price").textContent =
        item.price === null ? "Wert offen" : eur(item.price);
      $("total").textContent = "Boxenwert: " + eur(result.total);
      card.hidden = Boolean(
        duration && Date.now() - changedAt >= duration * 1000,
      );
    }
  } catch {
    card.hidden = true;
  } finally {
    setTimeout(tick, 2000);
  }
}

if (url === "/api/creator/preview") {
  const replay = () =>
    showItem({ name: "Beispielartikel", price: 19.9 }, 49.9, "");
  window.addEventListener("message", (event) => {
    if (
      event.origin === location.origin &&
      event.source === parent &&
      event.data === "lootvault-preview-replay"
    )
      replay();
  });
  replay();
} else {
  tick();
}
