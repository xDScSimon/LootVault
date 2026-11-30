document.getElementById("f").onsubmit = async (e) => {
  e.preventDefault();
  try {
    let r = await fetch("/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: document.getElementById("pw").value }),
    });
    if (r.ok) location.replace("/");
    else document.getElementById("msg").textContent = (await r.json()).detail;
  } catch (e) {
    document.getElementById("msg").textContent = "Server nicht erreichbar";
  }
};
if ("serviceWorker" in navigator && isSecureContext)
  navigator.serviceWorker.register("/sw.js?v=1110").catch(() => {});
