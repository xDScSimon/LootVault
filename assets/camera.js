let img = document.getElementById("photo"),
  last = "",
  path = location.pathname;
async function tick() {
  try {
    let r = await fetch(path + "/current", {
      cache: "no-store",
      signal: AbortSignal.timeout(4000),
    });
    if (!r.ok) throw Error();
    let x = await r.json();
    if (!x.key) {
      img.hidden = true;
      img.removeAttribute("src");
      last = "";
    } else if (x.key !== last) {
      last = x.key;
      img.hidden = true;
      img.src = path + "/photo?v=" + encodeURIComponent(last);
    }
  } catch (e) {
    img.hidden = true;
    last = "";
  } finally {
    setTimeout(tick, 500);
  }
}
img.onload = () => {
  img.hidden = false;
};
img.onerror = () => {
  img.hidden = true;
  last = "";
};
tick();
