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
        update(Profile(city="Mumbai"))
        self.assertFalse(view_cart().items)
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
            "RESEND_API_KEY": "test",
            "MAIL_FROM": "demo@example.com",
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
            post.return_value = httpx.Response(
                200,
                request=httpx.Request("POST", "https://example.com"),
                json={"id": "fake"},
            )
            self.assertEqual(
                asyncio.run(deliver(order.model_dump(), "tester@example.com")),
                "Email accepted",
            )
            self.assertEqual(
                post.call_args.kwargs["headers"]["Idempotency-Key"],
                "order-" + order.order_id,
            )
