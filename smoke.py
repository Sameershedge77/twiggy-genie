"""Run against a live server. Creates disposable users and simulated orders."""

import asyncio, os, httpx, json
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from contextlib import asynccontextmanager

url = os.getenv("BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def fresh(**p):
    return (
        httpx.post(url + "/api/eval/token", json=p, trust_env=False)
        .raise_for_status()
        .json()["token"]
    )


@asynccontextmanager
async def client(**p):
    async with httpx.AsyncClient(
        headers={"Authorization": "Bearer " + fresh(**p)}, trust_env=False
    ) as h:
        async with streamable_http_client(url + "/mcp", http_client=h) as (r, w, _):
            async with ClientSession(r, w) as c:
                await c.initialize()
                tools = (await c.list_tools()).tools
                assert len(tools) == 8 and all(t.outputSchema for t in tools)

                async def run(name, **args):
                    result = await c.call_tool(name, args)
                    assert not result.isError, str(result.content)[:200]
                    return result.structuredContent

                yield run


async def test():
    assert httpx.post(url + "/mcp", trust_env=False).status_code == 401
    async with client(
        diet="veg", city="Bengaluru", allergens=["peanut"]
    ) as a, client() as b:
        menu = await a("get_menu", restaurant_id="R001")
        assert menu["restaurants"][0]["id"] == "R001"
        assert (await a("add_to_cart", dish_id="D0001"))["ok"]
        assert not (await b("view_cart"))["items"]
        assert not (await a("place_order", confirmation_id="fake"))["ok"]
        key = (await a("preview_order"))["confirmation_id"]
        assert not (await b("place_order", confirmation_id=key))["ok"]
        await a("add_to_cart", dish_id="D0001", quantity=8)
        assert not (await a("place_order", confirmation_id=key))["ok"]
        key = (await a("preview_order"))["confirmation_id"]
        assert not (await a("place_order", confirmation_id=key, confirm_extra=True))[
            "ok"
        ]
        o = await a("place_order", confirmation_id=key, confirm_extra=True)
        assert o["status"] == "PLACED"
        assert not (await a("place_order", confirmation_id=key, confirm_extra=True))[
            "ok"
        ]
        assert not (await b("track_order", order_id=o["order_id"]))["ok"]
        assert (await a("cancel_order", order_id=o["order_id"]))[
            "status"
        ] == "CANCELLED"
        assert (await a("track_order"))["status"] == "CANCELLED"
        rs = {r["id"]: r for r in json.load(open("data/restaurants.json"))}
        ds = [
            d
            for d in json.load(open("data/dishes.json"))
            if rs[d["restaurant_id"]]["city"] == "Bengaluru"
        ]
        for check in (
            lambda d: d["veg_type"] != "veg",
            lambda d: not rs[d["restaurant_id"]]["is_open"],
            lambda d: "peanut" in d["allergens"] and d["veg_type"] == "veg",
        ):
            d = next(d for d in ds if check(d))
            assert not (await a("add_to_cart", dish_id=d["id"]))["ok"]
        assert "description" not in json.dumps(
            await a("search_restaurants", max_price=300)
        )
    print(
        "PASS • Streamable HTTP MCP, schemas, isolation, diet, allergy, closure, preview, replay, double approval and cancellation"
    )


if __name__ == "__main__":
    asyncio.run(test())
