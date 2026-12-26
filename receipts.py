"""Send a single transactional receipt for an order on a registered account."""

import os, asyncio, httpx
from contextlib import closing
from commerce import state, uid, connect


def queue_receipt(user, order):
    with closing(connect()) as c:
        email = c.execute("SELECT email FROM users WHERE id=?", (user,)).fetchone()[0]
    if not email:
        return "Guest · no email"
    if not os.getenv("RESEND_API_KEY") or not os.getenv("MAIL_FROM"):
        return "Email not configured"
    return "Queued"


async def deliver(order, email):
    lines = [f"{order['quantities'][d['id']]} × {d['name']}" for d in order["items"]]
    lines += [
        "Total ₹" + str(order["total"]),
        order["payment"],
        "This is a simulated order. No money was charged.",
    ]
    async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
        r = await client.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": "Bearer " + os.environ["RESEND_API_KEY"],
                "Idempotency-Key": "order-" + order["order_id"],
            },
            json={
                "from": os.environ["MAIL_FROM"],
                "to": [email],
                "subject": "Twiggy demo · Order confirmed " + order["order_id"],
                "text": "\n".join(lines),
            },
        )
        r.raise_for_status()
        return "Email accepted" if r.json().get("id") else "Email failed"


async def worker():
    import time, json, sqlite3

    while True:
        await asyncio.sleep(2)
        if not os.getenv("RESEND_API_KEY") or not os.getenv("MAIL_FROM"):
            continue
        try:
            with closing(connect()) as c:
                rows = c.execute(
                    """SELECT u.id,u.email,j.value FROM users u,json_each(u.state,'$.orders') j
                 WHERE u.email IS NOT NULL AND json_extract(j.value,'$.receipt.email_status')='Queued' LIMIT 12"""
                ).fetchall()
            for user, email, raw in rows:
                token = uid.set(user)
                try:
                    record = json.loads(raw)
                    receipt = record["receipt"]
                    try:
                        status = (
                            "Skipped"
                            if record.get("cancelled")
                            or time.time() - record["created"] > 3600
                            else await deliver(receipt, email)
                        )
                    except (httpx.HTTPError, ValueError, KeyError):
                        status = "Email failed"
                    with state(True) as s:
                        s["orders"][receipt["order_id"]]["receipt"][
                            "email_status"
                        ] = status
                finally:
                    uid.reset(token)
        except sqlite3.Error:
            continue
