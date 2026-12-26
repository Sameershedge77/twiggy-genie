import os, unittest, asyncio
from unittest.mock import patch, AsyncMock
import test_commerce
from commerce import view_cart, preview_order, place_order, Profile, uid
from main import update, payment, Payment
from agent import interpret, correct, kitchen
from receipts import deliver


class Upgrade(unittest.TestCase):
    setUp = test_commerce.Tests.setUp

    def test_city(self):
        key = preview_order().confirmation_id
        update(Profile(address="New address"))
        self.assertEqual(view_cart().quantities, {"D0001": 1})
        self.assertFalse(place_order(key).ok)
        update(Profile(city="Mumbai", address="New home"))
        self.assertEqual(view_cart().quantities, {"D0001": 1})
        self.assertEqual(preview_order().address, "New home, Mumbai")
        update(Profile())
        self.assertEqual(view_cart().quantities, {"D0001": 1})
        update(Profile(diet="jain"))
        self.assertFalse(view_cart().items)

    def test_payment(self):
        key = preview_order().confirmation_id
        payment(Payment(method="Card"))
        self.assertFalse(place_order(key).ok)
        self.assertEqual(place_order(preview_order().confirmation_id).payment, "Card")

    def test_names(self):
        self.assertEqual(correct("panner"), "paneer")
        self.assertEqual(kitchen("add from chat house 49")[0]["name"], "Chaat House 49")
        self.assertIsNone(kitchen("from Spice House 7")[0])

    @patch.dict(
        os.environ,
        {
            "GROQ_API_KEY": "test",
            "SENDGRID_API_KEY": "test",
            "MAIL_FROM": "Twiggy Genie <demo@example.com>",
            "SENDGRID_SANDBOX": "false",
        },
    )
    def test_providers(self):
        import httpx

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as post:
            post.return_value = httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [
                                    {"function": {"arguments": '{"query":"dosa"}'}}
                                ]
                            }
                        }
                    ]
                },
            )
            self.assertEqual(asyncio.run(interpret("dosaa"))["query"], "dosa")
            self.assertIn("api.groq.com", post.call_args.args[0])
            order = place_order(preview_order().confirmation_id)
            post.return_value = httpx.Response(202)

            async def send():
                return await deliver(order.model_dump(), "tester@example.com")

            self.assertEqual(asyncio.run(send()), "Email accepted")
            body = post.call_args.kwargs["json"]
            self.assertEqual(
                body["from"], {"email": "demo@example.com", "name": "Twiggy Genie"}
            )
            self.assertEqual(
                body["personalizations"][0]["to"], [{"email": "tester@example.com"}]
            )
            self.assertIn("₹343", body["content"][1]["value"])
            post.return_value = httpx.Response(403)
            self.assertEqual(asyncio.run(send()), "Email failed (HTTP 403)")
            with patch.dict(os.environ, {"SENDGRID_SANDBOX": "true"}):
                post.return_value = httpx.Response(200)
                self.assertIn("not sent", asyncio.run(send()))
                self.assertTrue(
                    post.call_args.kwargs["json"]["mail_settings"]["sandbox_mode"][
                        "enable"
                    ]
                )

    def test_languages(self):
        from languages import normalize_request as n, localized

        for phrase in [
            "मला दोन मसाला डोसे",
            "मुझे दो मसाला डोसा",
            "two masala dosa",
            "mujhe do masala dosa",
        ]:
            self.assertIn("masala dosa", n(phrase))
        for phrase in ["हो", "हाँ", "haan", "yes"]:
            self.assertEqual(n(phrase), "yes")
        for phrase in ["हो पण थांब", "हाँ लेकिन नहीं", "haan par ruko", "yes but wait"]:
            self.assertNotEqual(n(phrase), "yes")
        self.assertIn("मिनिटे", localized("choices", "20 min", "mr"))

    def test_descriptions(self):
        from languages import description

        for text, name in [
            ("soft steamed rice cakes with sambar", "idli"),
            ("crispy lentil crepe with potato filling", "masala dosa"),
            ("potato fritter in a bun", "vada pav"),
            ("crispy shells with tangy water", "pani puri"),
        ]:
            self.assertEqual(description(text), name)

    def test_reference(self):
        receipt = place_order(preview_order().confirmation_id)
        self.assertEqual(receipt.order_label, "Mysore Masala Dosa · TG-1001")

    def test_dish_first(self):
        from agent import plan
        import commerce as c

        async def call(tool, **args):
            return getattr(c, tool)(**args)

        def ask(text):
            return asyncio.run(plan(text, call))

        update(Profile(diet="veg"))
        with patch("agent.interpret", new_callable=AsyncMock) as model:
            model.return_value = {
                "query": "",
                "suggestions": ["Invented meal", "Kadai Paneer"],
            }
            kind, msg = ask("mujhe kuchh Teekha khana hai")
            self.assertIn("1. Kadai Paneer", msg)
            self.assertNotIn("Invented", msg)
            with c.state() as s:
                self.assertTrue(
                    all(c.dishes[i]["spice_level"] >= 4 for i in s["choices"])
                )
            model.return_value = {"query": "dessert", "suggestions": ["Rasmalai"]}
            _, msg = ask("Mujhe aur kuchh Meetha bhi khana hai")
            self.assertIn("1. Rasmalai", msg)
            _, names = ask("pahle Mujhe dishes ke naam to pata")
            self.assertIn("1. Rasmalai", names)
            self.assertNotIn("₹", names)
            self.assertEqual(view_cart().quantities, {"D0001": 1})
            self.assertEqual(ask("rasmalai")[0], "preview")
            self.assertEqual(model.await_count, 2)

    def test_mail_preflight(self):
        import httpx, receipts

        with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as post:
            post.return_value = httpx.Response(
                403, text="does not match a verified Sender Identity"
            )
            with self.assertLogs(level="WARNING") as log:
                asyncio.run(receipts.validate_config())
            self.assertIn("verify MAIL_FROM", str(log.output))
            self.assertTrue(
                post.call_args.kwargs["json"]["mail_settings"]["sandbox_mode"]["enable"]
            )

    def test_address_conversation(self):
        import commerce as c
        from agent import plan

        async def call(tool, **kw):
            return getattr(c, tool)(**kw)

        def ask(t):
            return asyncio.run(plan(t, call))

        stale = preview_order().confirmation_id
        self.assertEqual(ask("address address change kar sakte hain kya")[0], "address")
        self.assertFalse(place_order(stale).ok)
        self.assertEqual(
            ask("Mujhe adress change karna hai yah order ka")[0], "address"
        )
        self.assertEqual(ask("22 Demo Road, Mumbai")[0], "address_confirm")
        self.assertEqual(ask("haan")[0], "preview")
        self.assertEqual(view_cart().address, "22 Demo Road, Mumbai")
        self.assertEqual(view_cart().quantities, {"D0001": 1})
        self.assertEqual(ask("yes")[0], "placed")
        self.assertEqual(ask("change address for TG-1001")[0], "address")
        self.assertEqual(ask("12 Hill Street, Mumbai")[0], "address_confirm")
        self.assertEqual(ask("yes")[0], "service")
        self.assertEqual(c.track_order().address, "12 Hill Street, Mumbai")
        self.assertEqual(view_cart().address, "22 Demo Road, Mumbai")
        ask("change address for TG-1001")
        ask("56 Other Street")
        with c.state(True) as s:
            next(iter(s["orders"].values()))["created"] -= 60
        ask("yes")
        self.assertEqual(c.track_order().address, "12 Hill Street, Mumbai")
        self.assertEqual(ask("pay by UPI")[0], "service")
        self.assertEqual(view_cart().payment, "UPI / online")

class SharedTests(unittest.TestCase):
    setUp = test_commerce.Tests.setUp

    def test_host_review(self):
        from main import group, PartyAction, fresh, HTTPException
        code = group(PartyAction(action="create"))["code"]
        def act(action, **kw):
            return group(PartyAction(action=action, code=code, **kw))
        fresh(Profile())
        uid.set(2)
        act("join")
        version = act("add", dish_id="D0001")["version"]
        with self.assertRaises(HTTPException):
            act("collect", version=version)
        self.assertFalse(view_cart().items)
        uid.set(1)
        with self.assertRaises(HTTPException):
            act("collect", version=version-1)
        act("collect", version=version)
        self.assertEqual(view_cart().quantities["D0001"], 2)
        with self.assertRaises(HTTPException):
            act("collect", version=version)

    def test_meal(self):
        from agent import plan
        import commerce as c
        async def call(tool, **args):
            return getattr(c, tool)(**args)
        result = asyncio.run(plan("plan a meal for 2 people under ₹1500", call))
        self.assertEqual(result[0], "meal", result)
        self.assertIn("Meal for 2", result[1])
        self.assertEqual(asyncio.run(plan("add meal", call))[0], "preview")
        self.assertLessEqual(view_cart().total, 1500)
