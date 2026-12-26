const $ = (s) => document.querySelector(s),
  by = (id) => document.getElementById(id);
let savedCities = [];
let token = localStorage.twiggy,
  profile,
  orders,
  kitchens,
  cart,
  speak = false,
  busy = false,
  timer,
  guest = localStorage.guest === "1";
const esc = (x) =>
  String(x)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
function notice(msg) {
  if ($("dialog").open) {
    $("#err")?.remove();
    let item = document.createElement("p");
    item.id = "err";
    item.textContent = msg;
    $("#body").prepend(item);
    return;
  }
  $("#toast").textContent = msg;
  $("#toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("#toast").hidden = true), 4000);
}
window.onunhandledrejection = (e) => notice(e.reason.message);
async function request(path, body, method = body ? "POST" : "GET") {
  const r = await fetch("/api/" + path, {
    method,
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
  if (r.status === 401 && path !== "login") {
    localStorage.removeItem("twiggy");
    location.reload();
  }
  if (!r.ok) {
    const msg = (await r.json()).detail;
    throw Error(
      typeof msg === "string" ? msg : msg?.[0]?.msg || "Request failed",
    );
  }
  return r;
}
async function api(...args) {
  const data = await (await request(...args)).json();
  if (data.ok === false) throw Error(data.error);
  return data;
}
function modal(title, html) {
  $("#title").textContent = title;
  $("#body").innerHTML = html;
  $("dialog").showModal();
}
$("#close").onclick = () => $("dialog").close();
$("#mobile").onclick = () => $("aside").classList.add("open");
function hideCart() {
  $("aside").classList.remove("open");
}
$("#closeCart").onclick = hideCart;
function account(register = false) {
  modal(
    register ? "Create account" : "Welcome back",
    `<form id="login">Email<input type="email" required name="email">Password<input required type="password" minlength="8" name="password" placeholder="8 characters minimum"><button class="primary">${register ? "Create account" : "Sign in"}</button></form><button id="toggle">${register ? "Already registered? Sign in" : "New here? Create account"}</button><p>Guest carts stay separate from accounts.</p>`,
  );
  $("#toggle").onclick = () => account(!register);
  $("#login").onsubmit = async (e) => {
    e.preventDefault();
    localStorage.twiggy = (
      await api(
        register ? "signup" : "login",
        Object.fromEntries(new FormData(e.target)),
      )
    ).token;
    localStorage.guest = "0";
    location.reload();
  };
}
$("#account").onclick = async () => {
  if (guest) return account();
  await api("logout", {});
  localStorage.removeItem("twiggy");
  location.reload();
};
function settings() {
  const options = (arr) =>
    arr
      .map(
        (x) =>
          `<option ${[profile.city, profile.diet].includes(x) ? "selected" : ""}>${x}</option>`,
      )
      .join("");
  modal(
    "Your preferences",
    `<form id="prefs">City<select name="city">${options(["Bengaluru", "Mumbai", "Pune", "Delhi", "Hyderabad", "Chennai"])}</select>Delivery address<input name="address" required maxlength="180" value="${esc(profile.address)}"><details><summary>Use coordinates for ETA (defaults to city centre)</summary>Latitude<input type="number" step="any" name="lat" value="${profile.lat ?? ""}">Longitude<input type="number" step="any" name="lng" value="${profile.lng ?? ""}"></details>Diet<select name="diet">${options(["veg", "jain", "eggetarian", "nonveg"])}</select>Default budget (₹)<input name="budget" type="number" min="1" required value="${profile.budget}">Exclude allergens<br>${["peanut", "tree_nut", "dairy", "soy", "egg", "shellfish", "gluten"].map((x) => `<label><input type="checkbox" name="allergens" value="${x}" ${profile.allergens.includes(x) ? "checked" : ""}>${x.replace("_", " ")}</label>`).join("")}<p>Address changes keep your bag. Each city has a separate bag. Diet and allergy changes remove incompatible dishes. Review again after saving.</p><button class="primary">Save preferences</button></form>`,
  );
  $("#prefs").onsubmit = async (e) => {
    e.preventDefault();
    let f = new FormData(e.target);
    await api(
      "profile",
      {
        ...Object.fromEntries(f),
        lat: f.get("lat") || null,
        lng: f.get("lng") || null,
        allergens: f.getAll("allergens"),
      },
      "PUT",
    );
    location.reload();
  };
  $("#prefs select").onchange = () => {
    for (const key of ["lat", "lng"]) $("#prefs").elements[key].value = "";
    $("#prefs").elements.address.value = "City centre";
  };
}
$("#locationBtn").onclick =
  $("#settings").onclick =
  $("#edit").onclick =
    settings;
const stages = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];
const stageLabels = [
  "Placed",
  "Accepted",
  "Preparing",
  "Out for delivery",
  "Delivered",
];
function timeline(o) {
  const pos = stages.indexOf(o.status);
  return (
    '<div class="line"><div class="row"><b>Order #' +
    o.order_id.slice(-6) +
    "</b><b>₹" +
    o.total +
    "</b></div>" +
    "<p>" +
    o.items.map((d) => o.quantities[d.id] + " × " + esc(d.name)).join(", ") +
    "</p>" +
    "<small>" +
    esc(o.address) +
    " · " +
    esc(o.payment || "Cash on delivery") +
    " (demo)</small>" +
    (pos < 0
      ? "<p>Cancelled</p>"
      : '<ol class="journey">' +
        stageLabels
          .map(
            (label, i) =>
              '<li class="' +
              (i < pos ? "passed" : i === pos ? "current" : "") +
              '">' +
              label +
              "</li>",
          )
          .join("") +
        "</ol>") +
    "<small>" +
    esc(o.email_status || "") +
    "</small>" +
    (pos >= 0 && pos < 2
      ? '<button data-cancel="' + o.order_id + '">Cancel order</button>'
      : "") +
    "</div>"
  );
}
function historyView() {
  modal(
    "Track orders",
    '<div id="tracking"><small>Live simulation · stages advance every 20 seconds</small>' +
      (orders.map(timeline).join("") || "<p>No orders yet.</p>") +
      "</div>",
  );
}
async function syncOrders() {
  orders = (await api("me")).orders;
  const active = orders.find((o) => stages.slice(0, 4).includes(o.status));
  $("#historyBtn").textContent = active ? "Track order" : "Orders";
  let banner = $("#liveOrder");
  if (!banner) {
    banner = document.createElement("button");
    banner.id = "liveOrder";
    banner.onclick = () => $("#historyBtn").click();
    $("section").prepend(banner);
  }
  banner.hidden = !active;
  if (active)
    banner.textContent =
      "●  " +
      stageLabels[stages.indexOf(active.status)] +
      " · #" +
      active.order_id.slice(-6) +
      "   ·   Track order →";
  if ($("dialog").open && $("#tracking")) historyView();
}
$("#historyBtn").onclick = async () => {
  await syncOrders();
  historyView();
};
setInterval(() => {
  if (
    !document.hidden &&
    (($("dialog").open && $("#tracking")) ||
      orders?.some((o) => stages.slice(0, 4).includes(o.status)))
  )
    syncOrders().catch(() => {});
}, 6000);
function paymentOptions() {
  return (
    '<label>Payment · simulation only<select class="payment" aria-label="Payment method">' +
    ["Cash on delivery", "UPI / online", "Card"]
      .map(
        (x) =>
          "<option " +
          (cart.payment === x ? "selected" : "") +
          ">" +
          x +
          "</option>",
      )
      .join("") +
    "</select></label><small>No charge or payment details required.</small>"
  );
}
document.addEventListener("change", async (e) => {
  if (!e.target.matches(".payment")) return;
  const method = e.target.value;
  $("#actions")?.remove();
  await api("payment", { method }, "PUT");
  await refresh();
  await ask("Review");
});
function browse() {
  modal(
    "Explore " + profile.city,
    '<input id="filter" placeholder="Search a dish, cuisine or restaurant"><div id="list"></div>',
  );
  $("#filter").oninput = () => {
    const q = $("#filter").value.toLowerCase();
    $("#list").innerHTML =
      kitchens
        .map((r) => {
          const items = r.dishes.filter((d) =>
            (r.name + " " + r.cuisine + " " + d.name).toLowerCase().includes(q),
          );
          return items.length
            ? `<details class="line" ${q ? "open" : ""}><summary>${esc(r.name)} · ★ ${r.rating} · ${r.cuisine}</summary>${items.map((d) => `<div class="row"><div>${esc(d.name)} · ₹${d.price}<br><small>${d.veg_type} · Spice ${d.spice_level}/5 · ${d.eta_minutes} min<br>Allergens: ${d.allergens.join(", ") || "none listed"}</small></div><button class="plus" data-add="${d.id}">Add</button></div>`).join("")}</details>`
            : "";
        })
        .join("") || "No matching dishes.";
  };
  $("#filter").oninput();
}
$("#browse").onclick = browse;
function cards() {
  const groups = [
    /paneer butter|kadai paneer/,
    /biryani/,
    /dosa/,
    /noodles/,
    /pani puri/,
    /gulab jamun/,
  ];
  const dishes = kitchens
    .flatMap((r) => r.dishes.map((d) => ({ ...d, r })))
    .sort((a, b) => b.rating - a.rating);
  const picks = groups
    .map((g, i) => ({
      ...dishes.find(
        (d) => g.test(d.name.toLowerCase()) && d.price <= profile.budget,
      ),
      i,
    }))
    .filter((d) => d.id)
    .slice(0, 3);
  $("#cards").innerHTML =
    picks
      .map(
        (d) =>
          `<article><div class="photo" style="background-position:${(d.i % 3) * 50}% ${d.i < 3 ? 15 : 85}%"><span>★ ${d.rating}</span></div><div class="info"><b title="${esc(d.name)}">${esc(d.name.split(" (")[0])}</b><p>${esc(d.r.name)} · ${d.eta_minutes} min</p><div class="row"><strong>₹${d.price}</strong><button class="plus" data-add="${d.id}">Add +</button></div></div></article>`,
      )
      .join("") || "<p>Browse kitchens for more options.</p>";
}
async function refresh() {
  cart = await api("view_cart", {});
  $("#count").textContent = Object.values(cart.quantities).reduce(
    (x, y) => x + y,
    0,
  );
  $("#cart").innerHTML = cart.items.length
    ? cart.items
        .map(
          (d) =>
            `<div class="line"><b>${esc(d.name)}</b><p>${esc(kitchens.find((r) => r.id === d.restaurant_id)?.name || "")} · ${d.eta_minutes} min</p><div class="row"><div class="step"><button data-step="${d.id}" value="-1">−</button>${cart.quantities[d.id]}<button data-step="${d.id}" value="1">+</button></div>₹${d.price * cart.quantities[d.id]}</div></div>`,
        )
        .join("") +
      `<div class="row"><b>Total</b><b>₹${cart.total}</b></div><small>${esc(cart.address)} · ${cart.eta_minutes} min</small><div class="line">${paymentOptions()}</div><button class="primary" id="review">Review order →</button>`
    : `<div class="empty"><svg viewBox="0 0 100 90"><circle cx="50" cy="45" r="43" fill="#fff2df" stroke="none"/><g transform="rotate(-8 50 50)" stroke="#39261c" stroke-width="2.6"><path d="M27 35h46l4 40H23Z" fill="#ffb953"/><path d="M37 41V29a13 13 0 1 1 26 0v12M42 51v4m16-4v4M46 60q4 4 8 0"/></g><path stroke="#ec4a22" d="M80 22l5-7m-2 13 9-2M18 46l-7-2"/></svg><b>Nothing in the bag yet</b><p>Ask Genie or add a dish to get started.</p></div>`;
}
document.onclick = async (e) => {
  const b = e.target.closest("button");
  if (!b || busy) return;
  const { add, step, cancel, send } = b.dataset;
  if (add || step) {
    $("#actions")?.remove();
    await api(
      "add_to_cart?dish_id=" +
        (add || step) +
        (step
          ? "&mode=set&quantity=" + (cart.quantities[step] + Number(b.value))
          : ""),
      {},
    );
    await refresh();
    if (add) {
      $("dialog").close();
      notice("Added to your cart");
    }
  }
  if (cancel) {
    await api("cancel_order?order_id=" + cancel, {});
    $("#historyBtn").click();
  }
  if (b.id === "review") ask("Review");
  if (b.closest(".chips")) ask(b.textContent);
  if (send) ask(send);
};
function bubble(text, cls = "reply") {
  let el = document.createElement("div");
  el.className = cls;
  el.textContent = text;
  $("#messages").append(el);
  return el;
}
function chatMode() {
  $("#intro").hidden = true;
  $("#chat").hidden = false;
  hideCart();
}
$("#home").onclick = $("#reset").onclick = async () => {
  if (busy) return;
  await api("new-chat", {});
  $("#intro").hidden = false;
  $("#chat").hidden = true;
  $("#messages").replaceChildren();
  window.scrollTo(0, 0);
};
async function* rows(response) {
  let buf = "";
  for await (const chunk of response.body.pipeThrough(
    new TextDecoderStream(),
  )) {
    const lines = (buf + chunk).split("\n");
    buf = lines.pop();
    for (const line of lines) if (line) yield line;
  }
}
async function ask(text) {
  if (!text.trim() || busy) return;
  busy = true;
  chatMode();
  $("#prompt").value = "";
  $("#ask .primary").disabled = true;
  $("#actions")?.remove();
  bubble(text, "mine");
  let answer = bubble("Looking into that…");
  window.scrollTo(0, document.body.scrollHeight);
  try {
    let reply = "",
      kind = "",
      count = 0;
    for await (const line of rows(await request("chat", { text }))) {
      const o = JSON.parse(line);
      if (o.tool)
        answer.before(
          bubble(
            (o.ok ? "✓ " : "• ") +
              o.tool.replaceAll("_", " ") +
              " · " +
              o.ms +
              " ms",
            "trace",
          ),
        );
      if (o.delta) {
        reply += o.delta;
        answer.textContent = reply;
      }
      if (o.done) {
        kind = o.done;
        count = o.count || 0;
      }
      window.scrollTo(0, document.body.scrollHeight);
    }
    if (kind === "choices" && count) {
      const actions = document.createElement("div");
      actions.id = "actions";
      const lines = reply.split("\n");
      for (let i = 1; i <= count; i++) {
        const btn = document.createElement("button");
        btn.dataset.send = String(i);
        btn.className = "plus";
        btn.textContent =
          lines.find((x) => x.startsWith(i + ". "))?.split(" · ")[0] ||
          String(i);
        actions.append(btn);
      }
      answer.after(actions);
    }
    if (kind === "placed") {
      await syncOrders();
      answer.insertAdjacentHTML(
        "afterend",
        '<button id="trackNow" class="primary">Track order →</button>',
      );
      answer.nextElementSibling.onclick = () => $("#historyBtn").click();
    }
    if (kind === "preview" || (kind === "extra" && reply.includes("Proceed?")))
      answer.insertAdjacentHTML(
        "afterend",
        '<div id="actions"><button class="primary" data-send="yes">Yes, confirm</button> <button data-send="no">No, keep cart</button></div>',
      );
    if (kind === "preview")
      $("#actions").insertAdjacentHTML("afterbegin", paymentOptions() + "<br>");
    if (speak && window.speechSynthesis)
      speechSynthesis.speak(new SpeechSynthesisUtterance(reply));
    await refresh();
  } finally {
    busy = false;
    $("#ask .primary").disabled = false;
    window.scrollTo(0, document.body.scrollHeight);
  }
}
$("#ask").onsubmit = (e) => {
  e.preventDefault();
  ask($("#prompt").value);
};
$("#speaker").onclick = () => {
  speak = !speak;
  $("#speaker").classList.toggle("active", speak);
  if (!speak) window.speechSynthesis?.cancel();
};
$("#voice").onclick = () => {
  const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Speech) return notice("Try voice in Chrome over HTTPS.");
  const rec = new Speech();
  rec.lang = "en-IN";
  rec.onresult = (e) => {
    $("#prompt").value = e.results[0][0].transcript;
    $("#prompt").focus();
  };
  rec.onend = () => $("#voice").classList.remove("active");
  rec.onerror = () => notice("Check your microphone permissions.");
  rec.start();
  $("#voice").classList.add("active");
};
async function events() {
  let last = orders[0]?.order_id + orders[0]?.status;
  while (true) {
    try {
      for await (const line of rows(await request("events"))) {
        if (!line.startsWith("data:")) continue;
        const [id, status] = JSON.parse(line.slice(5));
        if (id + status === last) continue;
        last = id + status;
        const message =
          "Order " +
          id.slice(-6) +
          " · " +
          status.replaceAll("_", " ").toLowerCase();
        bubble(message, "trace");
        await syncOrders();
        if (!$("dialog").open) notice(message);
      }
    } catch {}
    await new Promise((resolve) => setTimeout(resolve, 4000));
  }
}
async function init() {
  if (!token) {
    localStorage.twiggy = token = (
      await api("eval/token", { city: "Bengaluru", diet: "veg" })
    ).token;
    localStorage.guest = "1";
    guest = true;
  }
  ({ profile, orders, saved_cities: savedCities = [] } = await api("me"));
  $("#account").textContent = guest ? "Sign in" : "Sign out";
  $("#city").textContent = profile.city;
  $("#diet").textContent = profile.diet;
  $("#tags").innerHTML = [
    profile.diet,
    "₹" + profile.budget + " budget",
    ...profile.allergens.map((x) => "No " + x),
  ]
    .map((x) => "<span>" + esc(x) + "</span>")
    .join("");
  kitchens = (await api("search_restaurants", [])).restaurants;
  cards();
  await refresh();
  if (savedCities.length)
    $("#cart").after(
      Object.assign(document.createElement("p"), {
        textContent:
          "Saved bags in " +
          savedCities.join(", ") +
          ". Switch city to restore.",
      }),
    );
  await syncOrders();
  events();
}
init();
