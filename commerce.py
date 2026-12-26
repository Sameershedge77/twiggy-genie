import json, os, sqlite3, math, time, secrets, hashlib
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal, Annotated
from pydantic import BaseModel, Field, model_validator
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

mcp = FastMCP(
    "Twiggy",
    host="0.0.0.0",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)
uid = ContextVar("user")
db = os.getenv("DB_PATH", "twiggy.db")


import psycopg
from psycopg_pool import ConnectionPool

url = os.getenv("DATABASE_URL", "").strip()
pool = (
    ConnectionPool(
        url,
        min_size=1,
        max_size=6,
        timeout=10,
        kwargs={"prepare_threshold": None, "connect_timeout": 8},
        check=ConnectionPool.check_connection,
    )
    if url
    else None
)
lock_suffix = " FOR UPDATE" if pool else ""


class PgSession:
    """Keep caller-managed transaction boundaries and portable parameter markers."""

    def __init__(self):
        self.conn = pool.getconn()

    def __enter__(self):
        return self

    def __exit__(self, typ, *args):
        if typ:
            self.conn.rollback()
        else:
            self.conn.commit()

    def close(self):
        try:
            self.conn.rollback()
        finally:
            pool.putconn(self.conn)

    def execute(self, sql, args=()):
        return self.conn.execute(sql.replace("?", "%s"), args)


def connect():
    return PgSession() if pool else sqlite3.connect(db, timeout=10)


def begin(c):
    if not pool:
        c.execute("BEGIN IMMEDIATE")


def schema():
    c = connect()
    try:
        if not pool:
            c.execute("PRAGMA journal_mode=WAL")
        with c:
            pk = "BIGSERIAL PRIMARY KEY" if pool else "INTEGER PRIMARY KEY"
            c.execute(
                f"CREATE TABLE IF NOT EXISTS users(id {pk},email TEXT UNIQUE,password TEXT,state TEXT NOT NULL)"
            )
            c.execute(
                'CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY,"user" BIGINT REFERENCES users(id),expires DOUBLE PRECISION)'
            )
            c.execute(
                "CREATE TABLE IF NOT EXISTS parties(code TEXT PRIMARY KEY,host BIGINT NOT NULL REFERENCES users(id),payload TEXT NOT NULL,expires DOUBLE PRECISION NOT NULL)"
            )
    finally:
        c.close()


schema()


@contextmanager
def state(write=False):
    c = connect()
    try:
        with c:
            if write:
                begin(c)
            s = json.loads(
                c.execute(
                    "SELECT state FROM users WHERE id=?"
                    + (lock_suffix if write else ""),
                    (uid.get(),),
                ).fetchone()[0]
            )
            yield s
            if write:
                c.execute(
                    "UPDATE users SET state=? WHERE id=?", (json.dumps(s), uid.get())
                )
    finally:
        c.close()


def catalog(name):
    with open("data/" + name + ".json") as f:
        return {i["id"]: i for i in json.load(f)}


restaurants = catalog("restaurants")
dishes = catalog("dishes")
centers = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.076, 72.8777),
    "Delhi": (28.6139, 77.209),
    "Hyderabad": (17.385, 78.4867),
    "Pune": (18.5204, 73.8567),
    "Chennai": (13.0827, 80.2707),
}
Diet = Literal["veg", "nonveg", "eggetarian", "jain"]
Qty = Annotated[int, Field(ge=0, le=99)]


class Profile(BaseModel):
    language: Literal["en", "hi", "mr", "hinglish"] = "en"
    diet: Diet = "veg"
    city: str = "Bengaluru"
    address: str = Field(default="City centre", max_length=180, min_length=1)
    budget: int = Field(default=500, gt=0, le=100000)
    allergens: list[str] = []
    lat: float | None = None
    lng: float | None = None

    @model_validator(mode="after")
    def check(self):
        self.city = self.city.strip().title().replace("Bangalore", "Bengaluru")
        if self.city not in centers:
            raise ValueError("Unsupported city")
        a, b = centers[self.city]
        if (self.lat, self.lng) != (None, None) and (
            self.lat is None
            or self.lng is None
            or abs(self.lat - a) > 0.5
            or abs(self.lng - b) > 0.5
        ):
            raise ValueError("Set both coordinates near your city")
        self.allergens = normalize(self.allergens)
        return self


def normalize(values):
    out = set()
    for v in values:
        v = v.lower().strip().replace(" ", "_").replace("-", "_").rstrip("s")
        if v == "nut":
            out.update(["tree_nut", "peanut"])
        else:
            out.add(
                {
                    "milk": "dairy",
                    "wheat": "gluten",
                    "prawn": "shellfish",
                    "groundnut": "peanut",
                    "treenut": "tree_nut",
                    "soya": "soy",
                }.get(v, v)
            )
    if out - {"tree_nut", "peanut", "shellfish", "dairy", "gluten", "egg", "soy"}:
        raise ValueError("Unsupported allergen")
    return sorted(out)


def allowed(d, diet, avoid):
    return (
        not set(avoid).intersection(d["allergens"])
        and not ("egg" in avoid and d["veg_type"] == "egg")
        and (
            diet == "nonveg"
            or (diet == "eggetarian" and d["veg_type"] != "nonveg")
            or (d["veg_type"] == "veg" and (diet != "jain" or d["jain_friendly"]))
        )
    )


def travel(r, p):
    a, b = centers[p["city"]] if p.get("lat") is None else (p["lat"], p["lng"])
    return math.ceil(
        111 * math.hypot(a - r["lat"], (b - r["lng"]) * math.cos(math.radians(a))) * 2
    )


class Dish(BaseModel):
    kitchen_name: str = ""
    origin_city: str = ""
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    travel_minutes: int
    dishes: list[Dish]


class Result(BaseModel):
    ok: bool = True
    error: str | None = None
    restaurants: list[Restaurant] | None = None
    items: list[Dish] | None = None
    quantities: dict[str, int] | None = None
    total: int | None = None
    budget: int | None = None
    eta_minutes: int | None = None
    address: str | None = None
    payment: str = "Cash on delivery"
    email_status: str | None = None
    confirmation_id: str | None = None
    expires_at: float | None = None
    extra_confirmation_required: bool = False
    order_id: str | None = None
    order_label: str = ""
    status: str | None = None


def fail(msg):
    return Result(ok=False, error=msg)


def find(
    p,
    restaurant_id=None,
    query="",
    cuisine="",
    diet=None,
    max_price=None,
    min_rating=0,
    max_eta_minutes=None,
    min_spice=1,
    max_spice=5,
    allergens=None,
    veg=False,
    open_only=True,
):
    matches = {}
    q = query.casefold().strip()
    for r in restaurants.values():
        if (
            r["city"] != p["city"]
            or (restaurant_id and restaurant_id != r["id"])
            or (open_only and not r["is_open"])
            or r["rating"] < min_rating
            or cuisine.lower() not in r["cuisine"].lower()
        ):
            continue
        matches[r["id"]] = Restaurant(**r, travel_minutes=travel(r, p), dishes=[])
    avoid = normalize(allergens or [])
    for d in dishes.values():
        r = matches.get(d["restaurant_id"])
        if (
            not r
            or not allowed(d, p["diet"], p["allergens"])
            or not allowed(d, diet or "nonveg", avoid)
        ):
            continue
        if veg and d["veg_type"] != "veg":
            continue
        eta = d["prep_minutes"] + r.travel_minutes
        if (
            (max_price != None and d["price"] > max_price)
            or (max_eta_minutes != None and eta > max_eta_minutes)
            or not min_spice <= d["spice_level"] <= max_spice
        ):
            continue
        if q and q not in " ".join([r.name, r.cuisine, d["name"]]).casefold():
            continue
        r.dishes.append(Dish(**d, eta_minutes=eta))
    return Result(
        restaurants=sorted(
            [r for r in matches.values() if r.dishes or restaurant_id],
            key=lambda r: -r.rating,
        )
    )


@mcp.tool()
def search_restaurants(
    query: str = "",
    cuisine: str = "",
    diet: Diet | None = None,
    max_price: int | None = None,
    min_rating: float = 0,
    max_eta_minutes: int | None = None,
    min_spice: int = 1,
    max_spice: int = 5,
    allergens: list[str] | None = None,
    veg: bool = False,
    open_only: bool = True,
) -> Result:
    """Open restaurants in profile city with matching dishes. Price per dish, rating of restaurant. Allergens are additional exclusions."""
    args = locals()
    with state() as s:
        try:
            return find(s["profile"], **args)
        except ValueError:
            return fail("Unknown allergen. Check your exclusions.")


@mcp.tool()
def get_menu(restaurant_id: str) -> Result:
    """Profile-compatible menu, including availability."""
    with state() as s:
        res = find(s["profile"], restaurant_id, open_only=False)
        return res if res.restaurants else fail("Restaurant unavailable in your city.")


def cart(s):
    p = s["profile"]
    items = []
    for i in s["cart"]:
        d = dishes[i]
        r = restaurants[d["restaurant_id"]]
        if not r["is_open"]:
            return fail("Kitchen closed or outside your city.")
        if not allowed(d, p["diet"], p["allergens"]):
            return fail("Blocked by your diet or allergens.")
        items.append(
            Dish(
                **d,
                kitchen_name=r["name"],
                origin_city=r["city"],
                eta_minutes=d["prep_minutes"] + travel(r, p),
            )
        )
    total = sum(d.price * s["cart"][d.id] for d in items)
    return Result(
        items=items,
        quantities=s["cart"],
        total=total,
        budget=p["budget"],
        payment=s.get("payment", "Cash on delivery"),
        address=p["address"] + ", " + p["city"],
        eta_minutes=max((d.eta_minutes for d in items), default=0),
        extra_confirmation_required=total > 2000 or total > p["budget"],
    )


@mcp.tool()
def view_cart() -> Result:
    """Current cart and total in INR."""
    with state() as s:
        return cart(s)


@mcp.tool()
def add_to_cart(
    dish_id: str,
    quantity: Qty = 1,
    mode: Literal["add", "set"] = "add",
    replace_dish_id: str | None = None,
    max_total: int | None = None,
    meal_extras: list[str] | None = None,
) -> Result:
    """Add servings, set absolute quantity (zero removes), or atomically replace one line. Above-budget drafts require separate approval at checkout."""
    with state(True) as s:
        if dish_id not in dishes:
            return fail("Unknown dish.")
        if (
            dish_id not in s["cart"]
            and restaurants[dishes[dish_id]["restaurant_id"]]["city"]
            != s["profile"]["city"]
        ):
            return fail("Choose a local kitchen for new items.")
        draft = s["cart"].copy()
        if replace_dish_id:
            if replace_dish_id not in draft:
                return fail("Missing item.")
            del draft[replace_dish_id]
        n = quantity + (draft.get(dish_id, 0) if mode == "add" else 0)
        if n > 99:
            return fail("Maximum 99 per dish.")
        if n:
            draft[dish_id] = n
        else:
            draft.pop(dish_id, None)
        if meal_extras:
            if len(meal_extras) > 2 or mode != "add" or replace_dish_id or quantity < 1:
                return fail("Invalid meal.")
            for i in meal_extras:
                if (
                    i not in dishes
                    or restaurants[dishes[i]["restaurant_id"]]["city"]
                    != s["profile"]["city"]
                ):
                    return fail("Meal unavailable.")
                draft[i] = draft.get(i, 0) + quantity
                if draft[i] > 99:
                    return fail("Maximum 99 per dish.")
        result = cart({**s, "cart": draft})
        if result.ok and max_total is not None and result.total > max_total:
            return fail(
                f"That would put your cart above ₹{max_total}. Your cart is unchanged."
            )
        if result.ok:
            s.update(cart=draft, preview=None, chat_id=None)
        return result


@mcp.tool()
def preview_order() -> Result:
    """Review exact cart. Show total and address, obtain explicit yes. If flagged, ask again separately before setting confirm_extra."""
    with state(True) as s:
        result = cart(s)
        if not result.ok or not result.items:
            return fail("Add a dish first.")
        result.confirmation_id = secrets.token_urlsafe(24)
        result.expires_at = time.time() + 300
        s.update(preview=result.model_dump(), chat_id=None)
        return result


stages = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def status(o):
    return (
        "CANCELLED"
        if o.get("cancelled")
        else stages[min(4, int((time.time() - o["created"]) // 20))]
    )


@mcp.tool()
def place_order(confirmation_id: str, confirm_extra: bool = False) -> Result:
    """Consume an unexpired preview once after approval. For flagged carts call once without confirm_extra, then ask again and retry with true."""
    with state(True) as s:
        prev = s.get("preview")
        result = cart(s)
        if (
            not prev
            or not confirmation_id
            or prev["confirmation_id"] != confirmation_id
            or prev["expires_at"] <= time.time()
            or result.quantities != prev["quantities"]
            or result.total != prev["total"]
            or result.payment != prev.get("payment")
            or result.address != prev["address"]
            or not result.ok
        ):
            return fail("Invalid or expired preview. Review your cart again.")
        if result.extra_confirmation_required and (
            not prev.get("warned") or not confirm_extra
        ):
            prev["warned"] = True
            return Result(
                ok=False,
                error=f"₹{result.total} exceeds your budget or ₹2,000. Please confirm again. Proceed?",
                extra_confirmation_required=True,
            )
        result.order_id = secrets.token_hex(8)
        result.order_label = label(
            result.items[0].name, len(result.items), len(s["orders"]) + 1
        )
        result.status = "PLACED"
        from receipts import queue_receipt

        result.email_status = queue_receipt(uid.get(), result)
        s["orders"][result.order_id] = dict(
            created=time.time(), receipt=result.model_dump()
        )
        s.update(cart={}, preview=None, chat_id=None, choices=[])
        return result


def label(name, count, number):
    return (
        name.split(" (")[0]
        + (f" +{count-1}" if count > 1 else "")
        + f" · TG-{1000+number}"
    )


def order(order_id, cancel=False):
    with state(cancel) as s:
        o = s["orders"].get(order_id or next(reversed(s["orders"]), None))
        if not o:
            return fail("Order not found.")
        if cancel:
            if status(o) not in stages[:2]:
                return fail("Cancellation closes when preparation starts.")
            o["cancelled"] = True
        return Result(**{**o["receipt"], "status": status(o)})


@mcp.tool()
def track_order(order_id: str = "") -> Result:
    """Track by ID, defaults to latest."""
    return order(order_id)


@mcp.tool()
def cancel_order(order_id: str) -> Result:
    """Cancel a placed or accepted order."""
    return order(order_id, True)
