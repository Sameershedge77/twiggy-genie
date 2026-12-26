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
