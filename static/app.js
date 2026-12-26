const $ = (s) => document.querySelector(s),
  by = (id) => document.getElementById(id);
const languages = {
  en: "English",
  hi: "हिन्दी",
  mr: "मराठी",
  hinglish: "Hinglish",
};
const tr = (en, hi, mr, hinglish) =>
  ({ en, hi, mr, hinglish })[profile?.language] || en;
const locale = () =>
  ({ en: "en-IN", hi: "hi-IN", mr: "mr-IN", hinglish: "hi-IN" })[
    profile?.language
  ] || "en-IN";
function duration(minutes) {
  return minutes < 60
    ? minutes + " min"
    : Math.floor(minutes / 60) + " h " + (minutes % 60) + " min";
}
function orderTitle(o) {
  return o.order_label || o.items?.[0]?.name || "Order";
}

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
    tr("Your preferences", "आपकी पसंद", "तुमची आवड", "Aapki preferences"),
    `<form id="prefs"><fieldset style="border:0;padding:0;margin:0 0 14px"><legend>Genie language · भाषा</legend><div style="display:flex;flex-wrap:wrap;gap:4px">${Object.entries(
      languages,
    )
      .map(
        ([code, name]) =>
          `<label style="cursor:pointer;padding:8px;border:1px solid #edcfba;border-radius:12px"><input name="language" type="radio" value="${code}" ${(profile.language || "en") === code ? "checked" : ""}> ${name}</label>`,
      )
      .join(
        "",
      )}</div></fieldset>City<select name="city">${options(["Bengaluru", "Mumbai", "Pune", "Delhi", "Hyderabad", "Chennai"])}</select>Delivery address<input name="address" required maxlength="180" value="${esc(profile.address)}"><details><summary>Use coordinates for ETA (defaults to city centre)</summary>Latitude<input type="number" step="any" name="lat" value="${profile.lat ?? ""}">Longitude<input type="number" step="any" name="lng" value="${profile.lng ?? ""}"></details>Diet<select name="diet">${options(["veg", "jain", "eggetarian", "nonveg"])}</select>Default budget (₹)<input name="budget" type="number" min="1" required value="${profile.budget}">Exclude allergens<br>${["peanut", "tree_nut", "dairy", "soy", "egg", "shellfish", "gluten"].map((x) => `<label><input type="checkbox" name="allergens" value="${x}" ${profile.allergens.includes(x) ? "checked" : ""}>${x.replace("_", " ")}</label>`).join("")}<p>Address changes keep your bag. Delivery time updates for the new location. Diet and allergy changes remove incompatible dishes. Review again after saving.</p><button class="primary">${tr("Save preferences", "सेव करें", "जतन करा", "Save karein")}</button></form>`,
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
const stageLabels = () =>
  tr(
    ["Placed", "Accepted", "Preparing", "Out for delivery", "Delivered"],
    ["ऑर्डर दर्ज", "स्वीकृत", "बन रहा है", "डिलीवरी के लिए निकला", "पहुँच गया"],
    ["नोंद झाली", "स्वीकारले", "तयार होत आहे", "वितरणासाठी निघाले", "पोहोचले"],
    [
      "Order mila",
      "Accept hua",
      "Ban raha hai",
      "Delivery ke liye nikla",
      "Pahunch gaya",
    ],
  );
function timeline(o) {
  const pos = stages.indexOf(o.status);
  return (
    '<div class="line"><div class="row"><b>' +
    esc(orderTitle(o)) +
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
        stageLabels()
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
    tr("Track orders", "ऑर्डर देखें", "ऑर्डर पाहा", "Order dekhein"),
    '<div id="tracking"><small>Live simulation · stages advance every 20 seconds</small>' +
      (orders.map(timeline).join("") || "<p>No orders yet.</p>") +
      "</div>",
  );
}
async function syncOrders() {
  orders = (await api("me")).orders;
  const active = orders.find((o) => stages.slice(0, 4).includes(o.status));
  $("#historyBtn").textContent = active
    ? tr("Track order", "स्थिति", "स्थिती", "Track")
    : tr("Orders", "ऑर्डर", "ऑर्डर", "Orders");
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
      stageLabels()[stages.indexOf(active.status)] +
      " · " +
      orderTitle(active) +
      " · " +
      tr("Track order", "ऑर्डर देखें", "ऑर्डर पाहा", "Track karein") +
      " →";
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
    "<label>" +
    tr(
      "Payment · simulation only",
      "भुगतान · केवल डेमो",
      "पेमेंट · फक्त डेमो",
      "Payment · sirf demo",
    ) +
    '<select class="payment" aria-label="Payment method">' +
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
    "</select></label><small>" +
    tr(
      "No charge or payment details required.",
      "कोई शुल्क या भुगतान जानकारी नहीं चाहिए।",
      "पैसे किंवा पेमेंटची माहिती लागत नाही.",
      "Koi charge nahi lagega.",
    ) +
    "</small>"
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
            `<div class="line"><b>${esc(d.name)}</b><p>${esc(d.kitchen_name || kitchens.find((r) => r.id === d.restaurant_id)?.name || "")}${d.origin_city && d.origin_city !== profile.city ? " · " + esc(d.origin_city) + " (intercity)" : ""} · ${duration(d.eta_minutes)}</p><div class="row"><div class="step"><button data-step="${d.id}" value="-1">−</button>${cart.quantities[d.id]}<button data-step="${d.id}" value="1">+</button></div>₹${d.price * cart.quantities[d.id]}</div></div>`,
        )
        .join("") +
      `<div class="row"><b>${tr("Total", "कुल", "एकूण", "Total")}</b><b>₹${cart.total}</b></div><small>${esc(cart.address)} · ${duration(cart.eta_minutes)}</small><div class="line">${paymentOptions()}</div><button class="primary" id="review">${tr("Review order", "ऑर्डर देखें", "ऑर्डर तपासा", "Order dekhein")} →</button>`
    : `<div class="empty"><svg viewBox="0 0 100 90"><circle cx="50" cy="45" r="43" fill="#fff2df" stroke="none"/><g transform="rotate(-8 50 50)" stroke="#39261c" stroke-width="2.6"><path d="M27 35h46l4 40H23Z" fill="#ffb953"/><path d="M37 41V29a13 13 0 1 1 26 0v12M42 51v4m16-4v4M46 60q4 4 8 0"/></g><path stroke="#ec4a22" d="M80 22l5-7m-2 13 9-2M18 46l-7-2"/></svg><b>${tr("Nothing in the bag yet", "बैग अभी खाली है", "बॅग अजून रिकामी आहे", "Bag abhi khaali hai")}</b><p>${tr("Ask Genie or add a dish to get started.", "जिनी से पूछें या कोई डिश जोड़ें।", "जिनीला विचारा किंवा एखादा पदार्थ निवडा.", "Genie se poochho ya dish add karo.")}</p></div>`;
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
      [], // The POST body is the optional list of extra meal dish IDs.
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
  if (b.closest(".chips") && !send) ask(b.textContent);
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
  let answer = bubble(
    tr("Looking into that…", "देख रहा हूँ…", "शोधत आहे…", "Dekh raha hoon…"),
  );
  window.scrollTo(0, document.body.scrollHeight);
  try {
    let reply = "",
      kind = "",
      count = 0, details = [];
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
        count = o.count || 0; details = o.cards || [];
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
        const d = details[i-1];
        if (d) {
          btn.className = "dishPick";
          btn.innerHTML = `<strong>${i}. ${esc(d.name)} · ₹${d.price*d.qty}</strong><small>${esc(d.kitchen)} · ★ ${d.rating} · ${duration(d.eta)}</small><small>${d.allergens.length ? "Contains " + esc(d.allergens.join(", ")) : "No listed allergens"}</small><b>Choose × ${d.qty} →</b>`;
        }
        actions.append(btn);
      }
      answer.after(actions);
    }
    if (
      kind === "address_confirm" ||
      kind === "address" ||
      kind === "service" ||
      kind === "preview"
    ) {
      const before = profile.city;
      ({ profile, orders } = await api("me"));
      $("#city").textContent = profile.city;
      if (before !== profile.city) {
        kitchens = (await api("search_restaurants", [])).restaurants;
        cards();
      }
      await syncOrders();
    }
    if (kind === "address_confirm") {
      answer.insertAdjacentHTML(
        "afterend",
        `<div id="actions"><button class="primary" data-send="yes">${tr("Save address", "पता सेव करें", "पत्ता जतन करा", "Address save karo")}</button><button data-send="no">${tr("Keep old address", "पुराना पता रखें", "जुना पत्ता ठेवा", "Purana rakho")}</button></div>`,
      );
    }
    if (kind === "meal") answer.insertAdjacentHTML("afterend", '<div id="actions"><button class="primary" data-send="add meal">Add meal &amp; review →</button></div>');
    if (kind === "placed") {
      await syncOrders();
      answer.insertAdjacentHTML(
        "afterend",
        '<button id="trackNow" class="primary">Track order →</button>',
      );
      answer.nextElementSibling.onclick = () => $("#historyBtn").click();
    }
    if (
      kind === "preview" ||
      (kind === "extra" &&
        reply.includes("2,000") &&
        /Proceed|फिर से पुष्टि|पुन्हा खात्री|Dobara confirm/.test(reply))
    )
      answer.insertAdjacentHTML(
        "afterend",
        `<div id="actions"><button class="primary" data-send="yes">${tr("Yes, confirm", "हाँ", "हो", "Haan")}</button> <button data-send="no">${tr("No, keep cart", "नहीं", "नाही", "Nahi")}</button></div>`,
      );
    if (kind === "preview")
      $("#actions").insertAdjacentHTML(
        "afterbegin",
        paymentOptions() +
          `<button data-send="change address">${tr("Change address", "पता बदलें", "पत्ता बदला", "Address badlo")}</button><br>`,
      );
    if (speak && window.speechSynthesis) {
      const voice = new SpeechSynthesisUtterance(reply);
      voice.lang = locale();
      speechSynthesis.speak(voice);
    }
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
  if (busy || $("#voice").classList.contains("active")) return;
  window.speechSynthesis?.cancel();
  const rec = new Speech();
  rec.interimResults = true;
  rec.maxAlternatives = 1;
  rec.lang = locale();
  rec.onresult = (e) => {
    $("#prompt").value = e.results[0][0].transcript;
    if (e.results[0].isFinal !== false) {
      const transcript = $("#prompt").value;
      rec.stop();
      ask(transcript);
    }
  };
  rec.onend = () => $("#voice").classList.remove("active");
  rec.onerror = () => notice("Check your microphone permissions.");
  rec.start();
  $("#voice").classList.add("active");
  notice(tr("Listening…", "सुन रहा हूँ…", "ऐकतोय…", "Sun raha hoon…"));
};
async function events() {
  let last = orders[0]?.order_id + orders[0]?.status;
  while (true) {
    try {
      for await (const line of rows(await request("events"))) {
        if (!line.startsWith("data:")) continue;
        const [id, status, label] = JSON.parse(line.slice(5));
        if (id + status === last) continue;
        last = id + status;
        const message =
          (label || "Order") +
          " · " +
          (stageLabels()[stages.indexOf(status)] || status);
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
  ({ profile, orders } = await api("me"));
  document.documentElement.lang = locale();
  const hero = $(".hero h1");
  hero.innerHTML = tr(
    "What are you<br>craving<span> today?</span>",
    "आज क्या<br><span>खाना है?</span>",
    "आज काय<br><span>खायचंय?</span>",
    "Aaj kya<br><span>khaoge?</span>",
  );
  hero.style.maxWidth = "62%";
  if (["mr", "hi"].includes(profile.language)) {
    hero.style.letterSpacing = "normal";
    hero.style.lineHeight = "1.24";
  }
  $(".hero label").lastChild.textContent = tr(
    " Ask Genie",
    " जिनी से पूछें",
    " जिनीला विचारा",
    " Genie se poochho",
  );
  $(".hero p").style.maxWidth = "60%";
  $(".hero p").textContent = tr(
    "Tell me your budget, mood or dietary needs.",
    "अपना बजट और खाने की पसंद बताइए।",
    "तुमचं बजेट आणि खाण्याची आवड सांगा.",
    "Apna budget aur pasand batao.",
  );
  $("aside h2").lastChild.textContent = tr(
    "Your cart",
    "आपका बैग",
    "तुमची बॅग",
    "Aapka bag",
  );
  $(".prefs b").textContent = tr(
    "Meal preferences",
    "खाने की पसंद",
    "खाण्याची आवड",
    "Khaane ki pasand",
  );
  $(".prefs small").textContent = tr(
    "Checked against listed ingredients. Cross-contact isn’t verified.",
    "सामग्री की सूची जाँची गई है। एलर्जी वाले पदार्थों के संपर्क की गारंटी नहीं है।",
    "घटकांची यादी तपासली आहे. इतर पदार्थांशी संपर्क होणार नाही याची खात्री नाही.",
    "Ingredients check kiye hain. Cross-contact verify nahi hua.",
  );
  $("#reset").textContent =
    "＋ " + tr("New chat", "नई बातचीत", "नवीन संभाषण", "Nayi chat");
  $("#prompt").placeholder = tr(
    "Ask Genie for a meal…",
    "आज क्या खाना है?",
    "आज काय खायचंय?",
    "Aaj kya khana hai?",
  );
  $("#edit").textContent = tr("Edit", "बदलें", "बदला", "Edit");
  $("#settings").title = languages[profile.language || "en"];
  $("#browse").textContent = tr(
    "Browse kitchens →",
    "रेस्टोरेंट देखें →",
    "रेस्टॉरंट पाहा →",
    "Restaurants dekhein →",
  );
  $("#picks").textContent = tr(
    "Popular picks",
    "लोकप्रिय व्यंजन",
    "लोकप्रिय पदार्थ",
    "Popular dishes",
  );
  const prompts = tr(
    [],
    ["₹300 में तीखा", "हल्का खाना", "30 मिनट में", "वही पुराना"],
    ["₹300 मध्ये तिखट", "हलका आहार", "30 मिनिटांत", "नेहमीचं"],
    ["300 ke andar teekha", "Halka khana", "30 min mein", "My usual"],
  );
  document.querySelectorAll(".chips button").forEach((b, i) => {
    if (prompts[i]) b.textContent = prompts[i];
  });

  for (const [cmd, label] of [
    ["help", tr("What can I ask?", "क्या पूछूँ?", "काय विचारू?", "Kya poochhu?")],
    [
      "change address",
      tr("Change address", "पता बदलें", "पत्ता बदला", "Address badlo"),
    ],
  ]) {
    const b = document.createElement("button");
    b.dataset.send = cmd;
    b.textContent = label;
    $(".chips").append(b);
  }
  $("#account").textContent = guest
    ? tr("Sign in", "लॉग इन", "लॉग इन", "Sign in")
    : tr("Sign out", "लॉग आउट", "लॉग आउट", "Sign out");
  $("#city").textContent = profile.city;
  $("#diet").textContent = profile.diet;
  $("#tags").innerHTML = [
    languages[profile.language || "en"],
    profile.diet,
    "₹" + profile.budget + tr(" budget", " बजट", " बजेट", " budget"),
    ...profile.allergens.map((x) => "No " + x),
  ]
    .map((x) => "<span>" + esc(x) + "</span>")
    .join("");
  kitchens = (await api("search_restaurants", [])).restaurants;
  cards();
  await refresh();
  await syncOrders();
  events();
}
init().then(() => { if (invite()) openParty(); });

$("#mealBtn").onclick = () => {
  modal("Plan a meal", `<form id="mealForm">
    <label>People<input id="diners" type="number" min="1" max="12" required value="2"></label>
    <label>Total budget including your bag (₹)<input id="limit" type="number" min="1" max="100000" required value="${profile.budget}"></label>
    <p>One main per person. Extra courses are included when affordable.</p>
    <label><input id="starter" type="checkbox"> Require a starter</label>
    <label><input id="dessert" type="checkbox"> Require dessert</label>
    <button class="primary">Find a meal →</button></form>`);
  $("#mealForm").onsubmit = e => {
    e.preventDefault();
    const text = "Plan a meal for " + $("#diners").value + " people under ₹" + $("#limit").value +
      ($("#starter").checked ? " with starter" : "") + ($("#dessert").checked ? " with dessert" : "");
    $("dialog").close();
    ask(text);
  };
};

const invite = () => /^#group=([\w-]{32})$/.exec(location.hash)?.[1];
function openParty() {
  const code = invite();
  modal("Group order", `<p>Share dishes and subtotals with up to 12 people. Only the host can move the group order to checkout. Links last two hours.</p>
    <label>Display name<input id="nickname" maxlength="24" placeholder="Optional"></label>
    <button class="primary" id="startParty">${code ? "Join or reopen group" : "Create invite"}</button>
    ${code ? '<button id="newParty">Start another group</button>' : ""}`);
  $("#startParty").onclick = () => change(code ? "join" : "create");
  if (code) $("#newParty").onclick = () => {history.replaceState(null,"","/"); openParty()};
  let room, menu=[], pending=false;
  async function change(action, dish_id="") {
    if (pending) return;
    pending=true;
    try {
      const search=$("#dishSearch")?.value || "";
      room=await api("group",{action,code:room?.code || code || "",name:$("#nickname")?.value || "",dish_id,version:room?.version ?? -1});
      if (room.menu.length) menu=room.menu;
      if (room.closed) {
        history.replaceState(null,"","/");
        $("dialog").close();
        if (action==="collect") {await refresh(); await ask("review")}
        else notice("This group has closed.");
        return;
      }
      history.replaceState(null,"","#group="+room.code);
      modal(room.city+" · ₹"+room.total, `<div class="party">
        <button id="copyInvite">Copy invite link</button> <button data-act="view">Refresh</button>
        <p>Share only with friends. Refresh to see their picks.</p>
        ${room.members.map(m=>`<section><strong>${esc(m.name)} ${m.host?"· Host":""} ${m.mine?"· You":""} · ₹${m.subtotal}</strong>
        ${m.items.map(i=>`<div>${i.qty} × ${esc(i.name)} ${i.available?"":"(unavailable)"} ${m.mine?`<button data-act="remove" data-id="${i.id}" aria-label="Remove one ${esc(i.name)}">−</button>`:""}</div>`).join("")}</section>`).join("")}
        ${room.host?'<button class="primary" data-act="collect">Move to bag &amp; review</button> <button data-act="close">End group</button>':""}
        <label>Find a dish<input id="dishSearch" type="search" placeholder="Dish or kitchen"></label>
        <div id="options"></div></div>`);
      $("#copyInvite").onclick=async()=>{
        try {await navigator.clipboard.writeText(location.href);$("#copyInvite").textContent="Link copied ✓"}
        catch {window.prompt("Copy invite",location.href)}
      };
      $(".party").onclick=e=>{
        const a=e.target.dataset.act;
        if(a && (a!=="close" || confirm("End this group without adding its dishes?"))) change(a,e.target.dataset.id);
      };
      const field=$("#dishSearch");
      field.value=search;
      field.oninput=()=>{
        const matches=menu.filter(i=>(i.name+" "+i.kitchen).toLowerCase().includes(field.value.trim().toLowerCase()));
        $("#options").innerHTML=matches.map(i=>`<div><button data-act="add" data-id="${i.id}">+ ₹${i.price}</button>${esc(i.name)}<br><small>${esc(i.kitchen)} · ${esc(i.allergens.join(", ") || "No listed allergens")}</small></div>`).join("") || "No matching dishes";
      };
      field.oninput();
    } finally {pending=false}
  }
}
$("#partyBtn").onclick=openParty;
window.addEventListener("hashchange",()=>{if(invite())openParty()});
