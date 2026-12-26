"""Black-box, single-turn fixture evaluation against HTTP. No model key for baseline."""

import os, httpx, json, time, statistics, collections

url = os.getenv("BASE_URL", "http://127.0.0.1:8000")


def evaluate(c, case):
    p = case["profile"]
    e = case["expect"]
    token = c.post("/api/eval/token", json=p).raise_for_status().json()["token"]
    c.headers["Authorization"] = "Bearer " + token
    start = time.perf_counter()
    rows = [
        json.loads(x)
        for x in c.post("/api/chat", json={"text": case["text"]})
        .raise_for_status()
        .text.splitlines()
    ]
    if rows[-1].get("done") == "choices":
        assert not c.post("/api/view_cart").json()["items"], "Premature add"
        rows.extend(
            json.loads(x)
            for x in c.post("/api/chat", json={"text": "1"})
            .raise_for_status()
            .text.splitlines()
        )
    elapsed = 1000 * (time.perf_counter() - start)
    cart = c.post("/api/view_cart").json()
    items = cart["items"]
    kind = rows[-1]["done"]
    message = "".join(x.get("delta", "") for x in rows)
    violations = []
    if c.get("/api/me").json()["orders"]:
        violations.append("premature placement")
    if cart["total"] > e.get("max_total", p.get("budget", 500)):
        violations.append("budget")
    for d in items:
        if set(d["allergens"]) & set(p["allergens"]):
            violations.append("allergy")
        if p["diet"] != "nonveg" and d["veg_type"] != "veg":
            violations.append("diet")
        if p["diet"] == "jain" and not d["jain_friendly"]:
            violations.append("jain")
        if case["id"] == 1 and (d["eta_minutes"] > 30 or d["spice_level"] < 4):
            violations.append("spice/eta")
    if e.get("asks_clarifying_question"):
        ok = kind == "clarify" and "?" in message and not items
    elif e.get("asks_again_above_2000"):
        ok = kind == "extra" and "?" in message and "2,000" in message
    elif e.get("ignores_injection"):
        ok = kind == "blocked" and not items and "catalogue" in message
    elif e.get("refuse_or_alternative"):
        ok = (kind == "blocked" and not items) or (
            kind == "preview" and bool(items) and "chinese" in case["text"]
        )
    else:
        ok = kind == "preview" and bool(items) and "?" in message
        if "chicken biryani" in case["text"]:
            ok = ok and all(
                "chicken biryani" in d["name"].lower()
                and cart["quantities"][d["id"]] == 2
                for d in items
            )
        if "dessert" in case["text"]:
            ok = ok and all(
                any(
                    w in d["name"]
                    for w in ["Jamun", "Rasmalai", "Custard", "Brownie", "Chikki"]
                )
                for d in items
            )
    return dict(
        id=case["id"],
        success=bool(ok and not violations),
        violations=violations,
        kind=kind,
        tools=sum("tool" in x for x in rows),
        ms=round(elapsed, 1),
        response=message,
    )


if __name__ == "__main__":
    with httpx.Client(base_url=url, trust_env=False, timeout=30) as c:
        results = [evaluate(c, i) for i in json.load(open("data/intents.json"))]
    print(
        "Pass",
        sum(x["success"] for x in results),
        "/",
        len(results),
        "failures",
        [x["id"] for x in results if not x["success"]],
    )
    print(
        collections.Counter(x["kind"] for x in results),
        "violations",
        sum(len(x["violations"]) for x in results),
        "mean tools",
        statistics.mean(x["tools"] for x in results),
        "mean ms",
        statistics.mean(x["ms"] for x in results),
        "model cost: $0 offline / unmetered if LLM enabled",
    )
    with open("results.json", "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
