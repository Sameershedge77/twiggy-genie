"""Conversational planner. Only an exact affirmative can enter checkout."""

import re, datetime, os, httpx
from commerce import travel, mcp, state, restaurants, dishes, Result
from pydantic import BaseModel, Field
from typing import Literal
from languages import normalize_request, description
from difflib import SequenceMatcher, get_close_matches


class Slots(BaseModel):
    intent: Literal["food", "address", "bag", "tracking", "help", "unsupported"] = (
        Field(
            default="food",
            description="Classify the request. Use unsupported for tasks outside this demo. Never infer checkout, cancellation or a change of payment.",
        )
    )
    suggestions: list[str] = Field(
        default_factory=list,
        max_length=6,
        description="Rank distinct matching base dish names from the menu.",
    )
    tone: Literal["spicy", "sweet", "light", "general"] = "general"

    query: str = Field(max_length=60)
    max_price: int | None = None
    max_eta_minutes: int | None = None
    min_spice: int = 1
    max_spice: int = 5
    diet: Literal["jain", "veg", "nonveg", "eggetarian"] | None = None
    allergens: list[
        Literal["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"]
    ] = []


async def interpret(text):
    """Optional read-only LLM tool selection; never grant a checkout capability."""
    groq = os.getenv("GROQ_API_KEY")
    if not groq and not os.getenv("LLM_KEY"):
        return None
    try:
        async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
            response = await client.post(
                (
                    "https://api.groq.com/openai/v1/chat/completions"
                    if groq
                    else os.getenv(
                        "LLM_URL", "https://api.openai.com/v1/chat/completions"
                    )
                ),
                headers={"Authorization": "Bearer " + (groq or os.environ["LLM_KEY"])},
                json={
                    "model": (
                        os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
                        if groq
                        else os.getenv("LLM_MODEL", "gpt-4.1-mini")
                    ),
                    "messages": [
                        {
                            "role": "system",
                            "content": "Correct misspelled dish names and interpret Marathi, Hindi, English and Hinglish. For ambiguous requests use an empty query. Infer the Indian menu dish from its description, even without the name. Use the nearest matching canonical dish or a short food keyword. For example steamed rice cakes means idli, lentil crepe with potato means masala dosa. Menu: "
                            + ", ".join(
                                sorted(
                                    {d["name"].split(" (")[0] for d in dishes.values()}
                                )
                            )
                            + ". Translate the food request into search filters. Query is a short English dish or cuisine substring. Allergens are exclusions. Never relax constraints. For a broad craving set tone and suggest varied menu items. For teekha use empty query and min_spice 4. For meetha use dessert. Never invent a price, restriction or diet.",
                        },
                        {"role": "user", "content": text},
                    ],
                    "tools": [
                        {
                            "type": "function",
                            "function": {
                                "name": "search_restaurants",
                                "description": "Suggest matching meals",
                                "parameters": Slots.model_json_schema(),
                            },
                        }
                    ],
                    "tool_choice": {
                        "type": "function",
                        "function": {"name": "search_restaurants"},
                    },
                },
            )
            return Slots.model_validate_json(
                response.json()["choices"][0]["message"]["tool_calls"][0]["function"][
                    "arguments"
                ]
            ).model_dump()
    except (TypeError, KeyError, IndexError, ValueError, httpx.HTTPError):
        return None


numbers = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "ten": 10,
    "do": 2,
    "ek": 1,
}


def number(s):
    return numbers[s] if s in numbers else int(s)


food_words = {
    word
    for d in dishes.values()
    for word in d["name"].split(" (")[0].lower().split()
    if len(word) >= 4
}


def correct(word):
    if word in food_words or len(word) < 4:
        return word
    return next(
        iter(get_close_matches(word, sorted(food_words), n=1, cutoff=0.79)), word
    )


def kitchen(text):
    """Preserve branch numbers and require a clear match before using a kitchen."""
    words = list(re.finditer(r"[a-z]+|\d+", text))
    scores = []
    for r in restaurants.values():
        name = r["name"].lower()
        parts = name.split()
        for i, w in enumerate(words):
            if w.group() != parts[-1] or i + 1 < len(parts):
                continue
            start = words[i + 1 - len(parts)].start()
            phrase = text[start : w.end()]
            score = SequenceMatcher(None, phrase, name).ratio()
            if score >= 0.8:
                scores.append((score, r, phrase))
    scores.sort(key=lambda x: -x[0])
    if scores and (len(scores) == 1 or scores[0][0] - scores[1][0] > 0.03):
        return scores[0][1], scores[0][2]
    return None, ""


async def plan(text, call):
    t = normalize_request(text)
    service = service_request(text, t)
    if service:
        if service[0] == "recheck":
            t = "review"
        elif service[0] == "lookup":
            t = "track"
        else:
            return service
    with state(True) as s:
        p = s["profile"]
        pending = s.get("chat_id")
        warned = (s.get("preview") or {}).get("warned", False)
        meal = s.pop("meal", None)
        browsing = s.pop("dish_list", False)
        choices = s.get("choices", [])
        chosen_qty = s.get("choice_qty", 1)
        s["choices"] = []
        context = s.get("filters", {})
        if t not in [
            "yes",
            "haan",
            "ha",
            "confirm",
            "yes please",
            "yes confirm",
            "हाँ",
        ]:
            s["chat_id"] = None
    if t in ["yes", "haan", "ha", "confirm", "yes please", "yes confirm", "हाँ"]:
        if not pending:
            return "clarify", "Which meal should I preview first?"
        o = await call("place_order", confirmation_id=pending, confirm_extra=warned)
        if not o.ok:
            return ("extra" if o.extra_confirmation_required else "blocked"), o.error
        return (
            "placed",
            f"{o.order_label} placed for ₹{o.total}. I’ll keep you posted here.",
        )
    if t in ["no", "nahi", "stop", "cancel"]:
        return "stopped", "I haven’t placed anything. Your cart is unchanged."
    if re.search(r"\b(track|status|where is|cancel order|cancel my order|kahan)\b", t):
        o = await call("track_order")
        if o.ok and "cancel" in t:
            o = await call("cancel_order", order_id=o.order_id)
        return (
            "tracking",
            o.error or f"{o.order_label} · {o.status.replace('_',' ').title()}",
        )

    async def preview():
        a = await call("preview_order")
        if not a.ok:
            return "clarify", "Your cart is empty. What are you craving?"
        with state(True) as s:
            if (s.get("preview") or {}).get("confirmation_id") != a.confirmation_id:
                return "blocked", "Your cart changed. Review it again."
            s["chat_id"] = a.confirmation_id
        lines = ", ".join(
            f"{a.quantities[d.id]} × {d.name} from {restaurants[d.restaurant_id]['name']}"
            for d in a.items
        )
        extra = (
            " This exceeds your budget or ₹2,000. I’ll ask twice."
            if a.extra_confirmation_required
            else ""
        )
        return (
            "preview",
            f"{lines}\n{a.payment} · Simulated payment\n₹{a.total} · {a.eta_minutes} min · {a.address}.{extra}\nPlace this order? Say yes to confirm.",
        )

    if t in (
        "checkout",
        "review",
        "preview",
        "order now",
        "place order",
        "place my order",
        "view cart",
        "cart",
    ):
        return await preview()

    async def add(i, n=1, old=None, mode="add", max_total=None):
        if n > 99:
            return "blocked", "Please choose up to 99 portions."
        a = await call(
            "add_to_cart",
            dish_id=i,
            quantity=n,
            replace_dish_id=old,
            mode=mode,
            max_total=max_total,
        )
        if not a.ok:
            return "blocked", a.error
        if not a.items:
            return "empty", "Your cart is now empty."
        return await preview()

    if t in (
        "add meal",
        "add plan",
        "add this meal",
        "meal add karo",
        "पूरा खाना जोड़ो",
        "जेवण जोडा",
    ):
        if (
            not meal
            or meal["until"] < time.time()
            or meal["profile"] != p
            or (await call("view_cart")).quantities != meal["cart"]
        ):
            return "clarify", "Your bag or plan changed. Ask me to plan a meal again."
        ids = meal["ids"]
        added = await call(
            "add_to_cart",
            dish_id=ids[0],
            quantity=meal["n"],
            meal_extras=ids[1:],
            max_total=meal["limit"],
        )
        if not added.ok:
            return "blocked", added.error
        return await preview()
    if choices and re.search(
        r"\b(second|first|third|[1-5]|dusra|pehla)\b.*(?:and|aur|फिर).*?(?:dessert|sweet|meetha)",
        t,
    ):
        k = re.search(r"\b(second|first|third|[1-5]|dusra|pehla)\b", t)[1]
        index = {"second": 2, "first": 1, "third": 3, "dusra": 2, "pehla": 1}.get(
            k, int(k) if k.isdigit() else 0
        ) - 1
        if index >= len(choices):
            return "clarify", "Which listed number?"
        cap = context.get("max_price", p["budget"])
        a = await call(
            "add_to_cart", dish_id=choices[index], quantity=chosen_qty, max_total=cap
        )
        if not a.ok:
            return "blocked", a.error
        remaining = cap - a.total
        found = await call(
            "search_restaurants",
            query="dessert",
            max_price=remaining,
            diet=context.get("diet"),
            allergens=context.get("allergens"),
        )
        sweets = {}
        for r in found.restaurants or []:
            for d in r.dishes:
                sweets.setdefault(base(d.id), d.id)
        if not sweets:
            return await preview()
        with state(True) as s:
            s.update(filters={**context, "max_price": cap, "query": "dessert"})
        kind, msg = shortlist(
            list(sweets.values())[:4], 1, p.get("language", "en"), "sweet"
        )
        return kind, f"Added {base(choices[index])} · ₹{remaining} left.\n" + msg
    if "usual" in t or "reorder" in t:
        with state() as s:
            prev = next(
                (o for o in reversed(s["orders"].values()) if not o.get("cancelled")),
                None,
            )
        if not prev:
            return "clarify", "No previous meals yet. What would you like?"
        i = next(iter(prev["receipt"]["quantities"]))
        return await add(i, prev["receipt"]["quantities"][i])
    lang = p.get("language", "en")
    if lang == "en" and re.search(
        r"\b(mujhe|naam|khana|batao|teekha|meetha|chahiye)\b", text.lower()
    ):
        lang = "hinglish"
    if choices:
        if re.search(
            r"naam|names?|which dishes|what dishes|list again|repeat|फिर से|नाव|नाम|पुन्हा|bata|dikhao",
            t,
        ):
            return shortlist(choices, chosen_qty, lang, names=True)
        t = re.sub(
            r"^(?:option |number |no\.? |i want |mujhe )?(\d)(?: wala| please| de do| add karo)?$",
            r"\1",
            t,
        )
        if browsing:
            match = [
                i
                for i in choices
                if t in (dishes[i]["name"].lower(), base(i).lower())
                or t
                in (
                    "add " + base(i).lower(),
                    base(i).lower() + " please",
                    base(i).lower() + " de do",
                    "mujhe " + base(i).lower() + " chahiye",
                )
            ]
            if len(match) == 1:
                return await add(
                    match[0], chosen_qty, max_total=context.get("max_price")
                )
    target, phrase = kitchen(t)
    if (
        choices
        and target
        and re.fullmatch(
            r"(?:from |choose |select |the )?" + re.escape(phrase) + r"(?: please)?", t
        )
    ):
        match = [i for i in choices if dishes[i]["restaurant_id"] == target["id"]]
        if len(match) == 1:
            return await add(match[0], chosen_qty, max_total=context.get("max_price"))
        return "clarify", "Which listed restaurant number should I use?"
    if choices:
        t = re.sub(
            r"^(?:add |choose |take )?(first|second|third|[1-5])(?: one| wala)?(?: add karo| please)?$",
            r"\1",
            t,
        )
    if choices and t in (
        "first",
        "second",
        "third",
        "1",
        "2",
        "3",
        "4",
        "5",
        "the first one",
        "the second one",
    ):
        k = {"first": 0, "second": 1, "third": 2}.get(
            t.replace("the ", "").replace(" one", ""), int(t) - 1 if t.isdigit() else 0
        )
        if k < len(choices):
            return await add(choices[k], chosen_qty, max_total=context.get("max_price"))
    edit = re.search(
        r"(?:make (?:it|that)|change (?:it )?to|quantity|kar do)\s+(\d+|one|two|three|four|five|ten|do|ek)\b",
        t,
    )
    swap = bool(re.search(r"\b(swap|replace|less spicy|milder|instead)\b", t))
    old = None
    n = 1
    options = {}
    if swap and t.startswith("less spicy"):
        with state() as s:
            swap = bool(s["cart"])
    if edit or swap or t.startswith("remove"):
        c = await call("view_cart")
        matches = [
            d
            for d in c.items
            if any(w in t.split() for w in d.name.lower().split() if len(w) > 3)
        ]
        if (
            len(c.items) == 1
            and not matches
            and (edit or not re.search(r"paneer|chicken|dosa|rice|biryani", t))
        ):
            matches = c.items
        if len(matches) != 1:
            return "clarify", "Which dish would you like to change?"
        d = matches[0]
        old = d.id
        if edit or t.startswith("remove"):
            qty = number(edit[1]) if edit else 0
            if (
                qty
                and context.get("max_price")
                and qty * d.price > context["max_price"]
            ):
                return (
                    "clarify",
                    "That exceeds your requested limit. What total should I use?",
                )
            return await add(
                old,
                qty,
                mode="set",
                max_total=context.get("max_price") if qty else None,
            )
        n = c.quantities[old]
        options = context.copy()
        options.pop("query", None)
        options.pop("min_spice", None)
        if "less spicy" in t or "milder" in t:
            options["max_spice"] = d.spice_level - 1
        t = re.split(r"\b(?:for|with|instead of)\b", t)[-1]
    else:
        qty = re.search(
            r"\b(?:order |get |add |for |^)(\d+|two|three|four|five|ten|do|ek)\b(?!\s*(?:min|rs|rupee|ke))",
            t,
        )
        if qty:
            n = number(qty[1])
        portions = re.search(
            r"\b(one|two|three|four|five|ek|do|[1-9]) (?=kadai|paneer|idli|masala|dosa|biryani|chicken|vada|pav|gulab|pani|veg)",
            t,
        )
        if portions:
            n = number(portions[1])
        if re.search(r"\b(for|order) (?:a |one )?\d+ minutes?", t):
            n = 1
    if not 1 <= n <= 99:
        return "clarify", "How many portions, between 1 and 99?"
    limit = re.search(
        r"(?:under|below|within|upto|up to|budget(?: of)?|less than|max|₹|rs\.?)\s*₹?\s*(\d[\d,]*)(?![\d,]|\s*min)",
        t,
    ) or re.search(r"(\d+)\s*(?:ke andar|se kam)", t)
    eta = re.search(r"(\d+)\s*min", t)
    if limit:
        options["max_price"] = int(limit[1].replace(",", ""))
    if eta:
        options["max_eta_minutes"] = int(eta[1])
    if re.search(r"\b(jain|जैन)\b", t):
        options["diet"] = "jain"
    elif re.search(r"(?<!non )(?<!non-)\b(veg|vegetarian|shakahari)\b", t):
        options["diet"] = "veg"
    if re.search(r"mild|not spicy|less spicy|kam (?:teekha|spicy)", t):
        options.setdefault("max_spice", 2)
    elif re.search(r"spicy|teekha|tikha|तीखा", t):
        options["min_spice"] = 4
    excluded = []
    for a in re.findall(
        r"(?:without |no |allergic to |avoid |bina )?(peanut|tree[_ ]nut|nut|egg|dairy|milk|soy|shellfish|gluten)s?(?:[ -]free)?",
        t,
    ):
        if re.search(r"without|\bno\b|allergic|avoid|free|bina|allergy", t):
            excluded.append(a)
    if excluded:
        options["allergens"] = list(set(options.get("allergens", []) + excluded))
    if re.search(
        r"plan (?:my |a )?(?:meal|lunch|dinner)|meal plan|main course|(?:meal|lunch|dinner|food) for (?:[0-9]+|one|two|three|four|five|six)\b|(?:\d+|do|teen|two|three|four|दोन|दो|तीन)\s*(?:people|persons|log|लोग|जण|लोक)",
        t,
    ):
        return await meal_plan(t, p, options, call)
    cheaper = bool(re.search(r"cheaper|less expensive|sasta|sasti|स्वस्त|सस्ता", t))
    more = bool(
        re.search(
            r"more options|other options|alternatives|something else|aur dikhao|और दिखाओ|आणखी",
            t,
        )
    )
    refine = bool(
        choices
        and (
            cheaper
            or more
            or re.search(
                r"indian|chinese|instead|faster|less spicy|only|under|within|mein|wala|rather|without",
                t,
            )
        )
    )
    if refine and not swap:
        prior = context.copy()
        for key in ("max_price", "max_eta_minutes", "max_spice"):
            if key in options and key in prior:
                options[key] = min(options[key], prior[key])
        if "allergens" in prior:
            options["allergens"] = sorted(
                set(prior["allergens"] + options.get("allergens", []))
            )
        if prior.get("diet") == "jain":
            options["diet"] = "jain"
        options = {**prior, **options}
        if cheaper:
            options["max_price"] = min(
                options.get("max_price", p["budget"]),
                dishes[choices[0]]["price"] * chosen_qty - 1,
            )
        if "faster" in t:
            d = dishes[choices[0]]
            options["max_eta_minutes"] = min(
                options.get("max_eta_minutes", 9999),
                d["prep_minutes"] + travel(restaurants[d["restaurant_id"]], p) - 1,
            )
        if "max_spice" in options:
            options.pop("min_spice", None)
        n = chosen_qty
    if target:
        t = t.replace(phrase, " ").strip()
    t = re.sub(r"[a-z]+", lambda m: correct(m.group()), t)
    if target:
        menu = await call("get_menu", restaurant_id=target["id"])
        if not menu.ok or not target["is_open"]:
            return "blocked", "That kitchen isn’t taking orders in your city."
    elif re.search(r"from [a-z ]+\d+\b", t) and not limit:
        return (
            "blocked",
            "I couldn’t find that restaurant in the catalogue. Try another kitchen.",
        )
    terms = sorted(
        set(d["name"].lower().split(" (")[0] for d in dishes.values())
        | {r["cuisine"].lower() for r in restaurants.values()}
        | set(
            "paneer chicken biryani dosa dessert salad noodles rice prawn chaat idli mutton fish brownie chocolate curry".split()
        )
        | {"chicken biryani", "hakka noodles", "fried rice"},
        key=lambda w: (-len(w), w),
    )
    query = description(t) or next((w for w in terms if w in t), None)
    if query:
        options["query"] = query
    elif refine:
        query = options.get("query")
    if re.search(r"\b(non[ -]?veg|non[ -]?vegetarian)\b", t) and p["diet"] != "nonveg":
        return (
            "blocked",
            "That conflicts with your diet. Would you like a vegetarian alternative?",
        )
    if re.search(r"\b(cheapest|cheap|budget friendly)\b", t):
        options.setdefault("max_price", p["budget"])
    if re.search(r"\b(thoda|kuch)\b", t) and not query and not options:
        options["max_price"] = p["budget"]
    hour = datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    ).hour
    mood = "light" in t or "healthy" in t
    if re.search(r"\b(pizza|burger|sushi|pasta|tacos|momos|steak|vegan)\b", t):
        return (
            "blocked",
            "I can’t verify that option on this menu. What else would you like?",
        )
    parsed = None
    broad = query in (
        None,
        "dessert",
        "desserts",
        "healthy",
        "street food",
        "south indian",
        "north indian",
        "chinese",
    )
    if (
        broad
        and not refine
        and not target
        and not swap
        and t not in ("something nice", "anything", "something")
    ):
        parsed = await interpret(text)
        if parsed:
            intent = parsed.get("intent")
            if intent in ("address", "help", "unsupported"):
                command = {
                    "address": "change address",
                    "help": "help",
                    "unsupported": "unsupported",
                }[intent]
                return service_request(command, command)
            if intent == "bag":
                return await preview()
            if intent == "tracking":
                order = await call("track_order")
                return (
                    "tracking",
                    order.error
                    or f"{order.order_label} · {order.status.replace('_',' ').title()}",
                )
            guess = parsed["query"].strip().lower()
            if (
                not query
                and "min_spice" not in options
                and guess
                and any(guess in name for name in terms)
            ):
                query = options["query"] = guess
            options["allergens"] = sorted(
                set(options.get("allergens", [])) | set(parsed.get("allergens", []))
            )
            for key in ("max_price", "max_eta_minutes", "max_spice"):
                value = parsed.get(key)
                if value is not None and (key != "max_spice" or value < 5):
                    options[key] = min(options.get(key, value), value)
            if parsed.get("min_spice", 1) > 1:
                options["min_spice"] = max(
                    options.get("min_spice", 1), parsed["min_spice"]
                )
            if parsed.get("diet"):
                options.setdefault("diet", parsed["diet"])
            if not options["allergens"]:
                options.pop("allergens")
    if (
        not options
        and not target
        and not swap
        and not re.search(
            "surprise|breakfast|lunch|dinner|snack|recommend|usual|kuch acha", t
        )
    ):
        return (
            "clarify",
            "What would you like to eat? Tell me a dish, cuisine, spice level or budget.",
        )
    with state(True) as s:
        s.update(filters=options, choices=[])
    result = await call("search_restaurants", **options)
    cap = (
        options.get("max_price")
        if options.get("max_price") is not None
        else p["budget"]
    )
    candidates = [
        (d, r)
        for r in result.restaurants
        if not target or target["id"] == r.id
        for d in r.dishes
        if d.id != old and d.price * n <= cap and not (more and d.id in choices)
    ]
    if not candidates:
        if refine:
            with state(True) as s:
                s.update(
                    choices=choices,
                    filters=context,
                    choice_qty=chosen_qty,
                    dish_list=browsing,
                )
            return (
                "clarify",
                "No further matches with those limits. Your previous choices are still available.",
            )
        if target:
            return (
                "blocked",
                f"{target['name']} has no matching dish within your limits. Try another kitchen?",
            )
        if query and not swap and not target:
            broader = await call(
                "search_restaurants",
                **{k: v for k, v in options.items() if k != "query"},
            )
            substitutes = [
                d for r in broader.restaurants for d in r.dishes if d.price * n <= cap
            ]
            if substitutes:
                alternative = max(substitutes, key=lambda d: (d.rating, -d.eta_minutes))
                with state(True) as s:
                    s.update(choices=[alternative.id], choice_qty=n)
                return (
                    "blocked",
                    f"No matching {query} within your limits at open kitchens. Instead, would you like {n} × {alternative.name} for ₹{alternative.price*n}? Reply 1 to preview.",
                )
        if n > 1 and not swap:
            prices = [d.price * n for r in result.restaurants for d in r.dishes]
            if not prices and query:
                prices = [
                    d["price"] * n
                    for d in dishes.values()
                    if query in d["name"].lower()
                ]
            if prices and max(prices) > 2000:
                return (
                    "extra",
                    f"I can’t fill that request within your limits here. Catalogue prices elsewhere reach ₹{max(prices)} for {n}. Above ₹2,000 I’ll ask twice. Would you like fewer portions?",
                )
        return (
            "blocked",
            "No exact match among open kitchens within your diet, allergy, time and price limits. Would you like another dish?",
        )
    preferred = (
        "Healthy"
        if mood
        else (
            "South Indian"
            if hour < 11
            else "Street Food" if 15 <= hour < 18 else "North Indian"
        )
    )
    if re.search(r"\bnon[ -]?veg", t):
        candidates = [pair for pair in candidates if pair[0].veg_type == "nonveg"]
        if not candidates:
            return "blocked", "No matching non-veg dishes available."
    candidates.sort(
        key=lambda pair: (
            pair[1].cuisine != preferred,
            -pair[0].rating,
            pair[0].eta_minutes,
            pair[0].price,
        )
    )
    if cheaper or "cheap" in t:
        candidates.sort(key=lambda pair: pair[0].price)
    if (
        not swap
        and not target
        and not re.search(r"surprise me|you choose|pick for me", t)
    ):
        if broad:
            tone = (
                "sweet"
                if query in ("dessert", "desserts")
                else (
                    "spicy"
                    if options.get("min_spice", 1) >= 4
                    else "light" if mood else (parsed or {}).get("tone", "general")
                )
            )
            ranked = {
                name.lower(): i
                for i, name in enumerate((parsed or {}).get("suggestions", []))
            }
            unique = {}
            for d, r in sorted(
                candidates,
                key=lambda pair: (
                    ranked.get(base(pair[0].id).lower(), 99),
                    pair[0].price if cheaper or "cheap" in t else pair[0].eta_minutes,
                    -pair[0].rating,
                ),
            ):
                unique.setdefault(base(d.id), d.id)
            return shortlist(list(unique.values())[:5], n, lang, tone)
        nearby = {}
        for d, r in sorted(
            candidates,
            key=lambda pair: (
                pair[1].travel_minutes,
                pair[0].eta_minutes,
                -pair[0].rating,
                pair[0].price,
            ),
        ):
            nearby.setdefault(r.id, (d, r))
        picks = list(nearby.values())[:5]
        with state(True) as s:
            s.update(choices=[d.id for d, r in picks], choice_qty=n)
        return (
            "choices",
            "Choose a kitchen near your delivery point"
            + (" (city centre estimate)" if p.get("lat") is None else "")
            + "\n"
            + "\n".join(
                f"{k}. {r.name} · ★ {r.rating}\n{n} × {d.name} · ₹{d.price*n} · {d.eta_minutes} min"
                for k, (d, r) in enumerate(picks, 1)
            )
            + "\nWhich kitchen? Tap a number or type its name.",
        )
    if re.search(r"show|suggest|find|recommend|options|what can", t) and not swap:
        picks = list(
            {d.name.split(" (")[0]: d for d, r in reversed(candidates)}.values()
        )[::-1][:3]
        with state(True) as s:
            s.update(choices=[d.id for d in picks], choice_qty=n)
        return (
            "choices",
            "\n".join(
                f"{k+1}. {restaurants[d.restaurant_id]['name']} · {d.name} · ₹{d.price} · {d.eta_minutes} min"
                for k, d in enumerate(picks)
            )
            + "\nWhich number would you like?",
        )
    return await add(candidates[0][0].id, n, old, max_total=options.get("max_price"))


def base(i):
    return dishes[i]["name"].split(" (")[0]


def shortlist(ids, n, lang, tone="general", names=False):
    """Bind every visible number to the exact offer, including after a recap."""
    idx = {"en": 0, "hi": 1, "mr": 2, "hinglish": 3}[lang]
    intro = {
        "spicy": (
            "In the mood for heat? Try these spicy picks.",
            "तीखा खाने का मन है? ये देखिए।",
            "तिखट खायचंय? हे पर्याय बघा.",
            "Teekha khane ka mann hai? Ye try karo!",
        ),
        "sweet": (
            "Something sweet? Here are a few desserts.",
            "कुछ मीठा हो जाए?",
            "काहीतरी गोड खाऊया?",
            "Kuch meetha ho jaaye?",
        ),
        "general": (
            "Here’s what you could try.",
            "ये विकल्प कैसे लगेंगे?",
            "हे पदार्थ कसे वाटतात?",
            "Inmein se kya pasand aayega?",
        ),
        "light": (
            "For a lighter meal, try these.",
            "हल्के खाने के लिए ये देखिए।",
            "हलका आहार हवा असेल तर हे बघा.",
            "Kuch halka chahiye? Ye dekho.",
        ),
    }
    lines = [
        (
            (
                "Just the dish names",
                "व्यंजनों के नाम",
                "पदार्थांची नावं",
                "Haan, ye rahe dishes ke naam",
            )[idx]
            if names
            else intro[tone][idx]
        )
    ]
    with state() as s:
        delivery = s["profile"]
    for k, i in enumerate(ids, 1):
        d = dishes[i]
        line = f"{k}. {base(i) if names else d['name']}"
        if not names:
            r = restaurants[d["restaurant_id"]]
            eta = d["prep_minutes"] + travel(r, delivery)
            line += (
                f" · {str(n)+' × ' if n>1 else ''}₹{d['price']}"
                + (f" · 🌶 {d['spice_level']}/5" if tone == "spicy" else "")
                + f"\n{r['name']} · {eta} min"
            )
        lines.append(line)
    lines.append(
        (
            "Which dish? Say its name or tap a number for a preview.",
            "किसका ऑर्डर देखें? नाम या नंबर बताइए।",
            "काय घेणार? नाव किंवा क्रमांक सांगा.",
            "Kya loge? Preview ke liye naam ya number batao.",
        )[idx]
    )
    with state(True) as s:
        s.update(choices=ids, choice_qty=n, dish_list=True)
    return "choices", "\n".join(lines)


from commerce import Profile, centers, status, stages
import time


def service_request(raw, t):
    """Handle account actions locally. Never send address turns to a model."""
    with state(True) as s:
        p = s["profile"]
        lang = p.get("language", "en")
        if lang == "en" and re.search(
            r"\b(kar|kya|mujhe|bhai|hai|batao|badlo|haan|nahi)\b", t
        ):
            lang = "hinglish"
        flow = s.pop("delivery_edit", {})
        lang = flow.get("lang", lang)

        def say(en, hi, mr, h):
            return {"en": en, "hi": hi, "mr": mr, "hinglish": h}[lang]

        def invalidate():
            s.update(preview=None, chat_id=None, choices=[])

        def done(msg):
            invalidate()
            return "service", msg

        if flow and t in ("no", "nahi", "cancel", "stop", "skip", "रद्द", "नको"):
            return done(
                say(
                    "Nothing changed.",
                    "कोई बदलाव नहीं हुआ।",
                    "काही बदलले नाही.",
                    "Kuch nahi badla.",
                )
            )
        approved = t in (
            "yes",
            "haan",
            "ha",
            "confirm",
            "yes please",
            "हाँ",
            "haan karo",
            "kar do",
            "save",
            "हो",
        )
        locked = say(
            "I can change a placed order only before preparation starts. Your delivery address is unchanged.",
            "खाना बनना शुरू होने के बाद पता नहीं बदल सकता।",
            "तयारी सुरू झाल्यावर पत्ता बदलता येत नाही.",
            "Preparation shuru hone ke baad address nahi badal sakta.",
        )
        if flow and flow["until"] < time.time():
            return done(
                say(
                    "Address edit expired. Please start again.",
                    "पता फिर से बताएं।",
                    "पत्ता पुन्हा सांगा.",
                    "Address edit expire hua. Phir se shuru karein.",
                )
            )
        if flow.get("proposal") and approved:
            proposal = flow["proposal"]
            if flow.get("id"):
                o = s["orders"].get(flow["id"])
                if not o or status(o) not in stages[:2]:
                    return done(locked)
                receipt = o["receipt"]
                dest = proposal["address"] + ", " + proposal["city"]
                receipt.update(
                    address=dest,
                    eta_minutes=max(
                        d["prep_minutes"]
                        + travel(restaurants[d["restaurant_id"]], proposal)
                        for d in receipt["items"]
                    ),
                )
                return done(
                    receipt["order_label"]
                    + " · "
                    + say(
                        "Updated delivery to ",
                        "नया पता ",
                        "नवीन पत्ता ",
                        "Naya address ",
                    )
                    + dest
                )
            if p != flow["original"]:
                return done(
                    "Your profile changed. Please request the address change again."
                )
            s["profile"] = Profile(**proposal).model_dump()
            invalidate()
            return (
                ("recheck", "")
                if s["cart"]
                else (
                    "service",
                    say(
                        "Saved delivery address",
                        "नया पता सेव हुआ",
                        "नवीन पत्ता जतन केला",
                        "Address save hua",
                    )
                    + " · "
                    + proposal["address"]
                    + ", "
                    + proposal["city"],
                )
            )
        addr = re.search(
            r"\b(?:ad+d?re+s+|location|patta|pata (?=badal|badlo|change)|deliver(?:y)? (?:it )?(?:to|at)|deliver my order to|change (?:my )?city)\b|पता बदल|पत्ता|पते|पत्त्यावर|लोकेशन|एड्रेस|अड्रेस",
            raw,
            re.I,
        )
        if addr or flow:
            invalidate()
            ref = re.search(r"\btg[ -]?(\d+)\b", t)
            if not flow or ref:
                oid = None
                active = [k for k, v in s["orders"].items() if status(v) in stages[:4]]
                if ref:
                    oid = next(
                        (
                            k
                            for k, v in s["orders"].items()
                            if v["receipt"]["order_label"].endswith("TG-" + ref[1])
                        ),
                        None,
                    )
                    if not oid:
                        return done(
                            "I couldn't find that order. Check the number in Orders."
                        )
                elif re.search(
                    r"previous order|delivered order|placed order|active order|current order|already ordered|ongoing order",
                    t,
                ) or (
                    not s["cart"]
                    and active
                    and "profile" not in t
                    and "next order" not in t
                ):
                    if len(active) != 1:
                        return done(
                            "Please say the order number, for example ‘change address for TG-1001’."
                        )
                    oid = active[0]
                flow = dict(id=oid, original=p, lang=lang, until=time.time() + 300)
            oid = flow["id"]
            if oid and status(s["orders"][oid]) not in stages[:2]:
                return done(locked)
            current = (
                s["orders"][oid]["receipt"]["address"]
                if oid
                else p["address"] + ", " + p["city"]
            )
            target = (
                s["orders"][oid]["receipt"]["order_label"]
                if oid
                else say(
                    "Profile & bag",
                    "प्रोफ़ाइल और बैग",
                    "प्रोफाइल आणि बॅग",
                    "Profile aur bag",
                )
            )
            prompt = (
                target
                + " · "
                + current
                + "\n"
                + say(
                    "What’s the new street address and city? Say cancel to stop.",
                    "नया पता और शहर बताइए। रोकने के लिए नहीं कहें।",
                    "नवीन पत्ता आणि शहर सांगा. थांबण्यासाठी नाही म्हणा.",
                    "Haan, naya address aur city batao. Rokne ke liye nahi bolo.",
                )
            )
            value = raw.strip(" .!?।")
            if addr:
                m = re.search(
                    r"(?:address|adress|location|city|deliver(?:y)?(?: my order| it)?)\s*(?:change\s+)?(?:to|at|is|:|करके)\s*(.+)",
                    value,
                    re.I,
                )
                value = m[1] if m else ""
            if (
                not value
                or approved
                or re.search(
                    r"^(?:help|ok|review|checkout|track|order|add|what|show|change|can i|how|mujhe)\b",
                    value,
                    re.I,
                )
            ):
                flow.pop("proposal", None)
                s["delivery_edit"] = flow
                return "address", prompt
            if re.search(
                r"\b(kolkata|goa|noida|jaipur|ahmedabad|gurgaon|gurugram|lucknow|nagpur|kochi|surat|indore)\b",
                value,
                re.I,
            ):
                flow.pop("proposal", None)
                s["delivery_edit"] = flow
                return "address", say(
                    "Please use one of these cities",
                    "इन शहरों में से चुनें",
                    "यापैकी शहर निवडा",
                    "In cities mein se choose karo",
                ) + " · " + ", ".join(centers)
            city = current.rsplit(", ", 1)[-1]
            for alias, name in {
                "bangalore": "Bengaluru",
                "मुंबई": "Mumbai",
                "पुणे": "Pune",
                "दिल्ली": "Delhi",
                "बेंगलुरु": "Bengaluru",
                "चेन्नई": "Chennai",
                "हैदराबाद": "Hyderabad",
            }.items():
                value = re.sub(re.escape(alias) + r"$", name, value, flags=re.I)
            for name in centers:
                if re.search(r"\b" + name + "$", value, re.I):
                    city = name
                    value = value[: -len(name)].rstrip(", ")
                    break
            if oid and city != current.rsplit(", ", 1)[-1]:
                return done(
                    say(
                        "Placed orders cannot move to another city.",
                        "दूसरे शहर में नहीं भेज सकते।",
                        "दुसऱ्या शहरात पाठवता येत नाही.",
                        "Placed order ka city nahi badal sakta.",
                    )
                )
            if not 3 <= len(value) <= 180 or not any(c.isalpha() for c in value):
                flow.pop("proposal", None)
                s["delivery_edit"] = flow
                return "address", prompt
            flow["proposal"] = dict(p, address=value, city=city, lat=None, lng=None)
            s["delivery_edit"] = flow
            return "address_confirm", target + "\n" + value + ", " + city + "\n" + say(
                "Use this address? Yes saves it. No keeps the old one.",
                "यह पता रखें? हाँ या नहीं।",
                "हा पत्ता वापरायचा? हो किंवा नाही.",
                "Ye address save karun? Haan ya nahi.",
            )
        if re.fullmatch(
            r"(?:hello|hi|hey|help|help me|what can you do|kya kar sakte ho|मदद|मदत|नमस्ते|नमस्कार)(?: genie)?",
            t,
        ):
            return done(
                say(
                    "I can suggest meals, edit your bag, change the address or payment method, and track or cancel an order. What would you like?",
                    "मैं खाना सुझा सकता हूँ, बैग, पता या भुगतान बदल सकता हूँ और ऑर्डर देख या रद्द कर सकता हूँ।",
                    "मी पदार्थ सुचवू शकतो, बॅग, पत्ता किंवा पेमेंट बदलू शकतो आणि ऑर्डर पाहू किंवा रद्द करू शकतो.",
                    "Main dishes suggest kar sakta hoon, bag, address aur payment badal sakta hoon, aur order track ya cancel kar sakta hoon.",
                )
            )
        if re.search(
            r"unsupported|refund|driver|delivery boy|call restaurant|coupon|discount|book a table|weather|जमा पैसे|रिफंड",
            t,
        ):
            return done(
                say(
                    "I can’t do that in this demo. I can check your order or help edit your bag.",
                    "यह सुविधा उपलब्ध नहीं है। मैं ऑर्डर या बैग देख सकता हूँ।",
                    "ही सुविधा उपलब्ध नाही. ऑर्डर किंवा बॅग पाहू का?",
                    "Ye feature abhi nahi hai. Order track karun ya bag dikhaun?",
                )
            )
        if re.fullmatch(
            r"(?:change (?:my )?payment(?: method)? to |pay (?:by |with )?|switch to |use )?(cash(?: on delivery)?|cod|upi|online|card|कार्ड|कैश|रोख|यूपीआई)(?: kar do| please)?",
            t,
        ):
            method = (
                "UPI / online"
                if re.search("upi|online|यूपीआई", t)
                else "Card" if re.search("card|कार्ड", t) else "Cash on delivery"
            )
            s["payment"] = method
            invalidate()
            return ("recheck", "") if s["cart"] else ("service", "Demo · " + method)
        if re.search(r"payment method|change payment|payment change|पेमेंट बदल", t):
            return done("Demo · Cash on delivery, UPI / online, Card?")
        if re.fullmatch(
            r"(?:show (?:my )?|what.s (?:in )?(?:my )?)?(?:bag|cart|basket)|(?:bag|cart) dikha(?:o)?|बैग दिखाओ|बॅग दाखवा",
            raw.lower().strip("?. "),
        ):
            return "recheck", ""
        if re.fullmatch(
            r"track(?: my)? order|order (?:track karo|kidhar hai|status batao)|where.s my food|मेरा खाना कहाँ है",
            t,
        ):
            return "lookup", ""
        if not s["cart"] and re.search("delivered order|previous order", t):
            return done(locked)
    return None


def course(name):
    if name in (
        "Peanut Chikki",
        "Chocolate Brownie",
        "Gulab Jamun",
        "Rasmalai",
        "Fruit Custard",
    ):
        return "dessert"
    if name in (
        "Pani Puri",
        "Vada Pav",
        "Medu Vada",
        "Dabeli",
        "Bhel Puri",
        "Sprouts Chaat",
        "Fish Fry",
        "Chilli Paneer",
        "Veg Manchurian",
        "Paneer Tikka Salad",
    ):
        return "starter"
    return "main"


async def meal_plan(text, p, options, call):
    """One main per diner. Optional courses are only offered when the whole bag fits."""
    match = re.search(
        r"\b(\d+|one|two|three|four|five|six|do|teen|char|ek|दो|तीन|दोन)\s*(?:people|persons?|diners?|friends|log|लोग|जण|लोक)",
        text,
    ) or re.search(
        r"\bfor (\d+|one|two|three|four|five|six)\b(?!\s*(?:min|rs|rupee))", text
    )
    token = match[1] if match else "1"
    n = (
        int(token)
        if token.isdigit()
        else {**numbers, "six": 6, "teen": 3, "char": 4, "दो": 2, "तीन": 3, "दोन": 2}[
            token
        ]
    )
    if not 1 <= n <= 12:
        return "clarify", "How many people? I can plan for 1–12."
    limit = options.get("max_price", p["budget"])
    existing = await call("view_cart")
    available = (limit - existing.total) // n
    if available <= 0:
        return (
            "blocked",
            "Your bag already uses this budget. Remove an item or raise the limit.",
        )
    options = {**options, "max_price": available}
    if re.search(r"non[ -]?veg", text) and p["diet"] != "nonveg":
        return "blocked", "That meal conflicts with your diet."
    result = await call("search_restaurants", **options)
    pools = {"main": [], "dessert": [], "starter": []}
    for r in result.restaurants or []:
        for d in r.dishes:
            kind = course(base(d.id))
            if (
                kind == "main"
                and "nonveg" in text.replace(" ", "")
                and d.veg_type != "nonveg"
            ):
                continue
            pools[kind].append(d)
    for choices in pools.values():
        choices.sort(key=lambda d: (d.price, -d.rating, d.eta_minutes))
    required = ["main"]
    if re.search("starter|appetizer", text):
        required.insert(0, "starter")
    if re.search("dessert|sweet|meetha|मीठा|गोड", text):
        required.append("dessert")
    cost = lambda kinds: sum(pools[k][0].price for k in kinds)
    if any(not pools[k] for k in required) or cost(required) > available:
        return (
            "blocked",
            f"I can’t fit the requested courses for {n} within ₹{limit} including your bag. Try fewer courses or a larger budget.",
        )
    if len(required) == 1:
        for k in ("dessert", "starter"):
            if pools[k] and cost(required + [k]) <= available:
                required.append(k)
    spare = available - cost(required)
    selected = []
    for k in required:
        low = pools[k][0].price
        pick = max(
            (d for d in pools[k] if d.price <= low + spare),
            key=lambda d: (d.rating, -d.eta_minutes, -d.price),
        )
        spare -= pick.price - low
        selected.append(pick)
    total = sum(d.price * n for d in selected)
    with state(True) as s:
        s["meal"] = {
            "ids": [d.id for d in selected],
            "n": n,
            "limit": limit,
            "cart": existing.quantities,
            "profile": p,
            "until": time.time() + 300,
        }
    return (
        "meal",
        f"Meal for {n} · ₹{limit} budget\n"
        + "\n".join(
            f"{n} × {d.name} · ₹{d.price*n} · {restaurants[d.restaurant_id]['name']}"
            for d in selected
        )
        + f"\nMeal ₹{total} · ₹{total//n} per person\nBag after adding ₹{existing.total+total} · ₹{limit-existing.total-total} left\nSay ‘add meal’ to review before ordering.",
    )
