"""SendGrid transactional receipts for simulated orders."""

import os, asyncio, httpx, re, logging
from contextlib import closing
from email.utils import parseaddr
from html import escape
from commerce import pool, psycopg, state, uid, connect, restaurants


def key():
    return (
        os.getenv("SENDGRID_API_KEY", "")
        .strip()
        .strip(chr(34) + chr(39))
        .removeprefix("Bearer ")
        .strip()
    )


def sender():
    return parseaddr(os.getenv("MAIL_FROM") or os.getenv("SENDGRID_FROM_EMAIL", ""))[1]


def configured():
    return bool(key() and re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", sender()))


def queue_receipt(user, order):
    with closing(connect()) as c:
        email = c.execute("SELECT email FROM users WHERE id=?", (user,)).fetchone()[0]
    if not email:
        return "Guest · no email"
    if not configured():
        return "Email not configured"
    return "Queued"


def message(order, email):
    oid = order.get("order_label") or "Your order"
    items = []
    for dish in order["items"]:
        qty = order["quantities"][dish["id"]]
        kitchen = restaurants[dish["restaurant_id"]]["name"]
        items.append(f"{qty} × {dish['name']} · {kitchen} · ₹{qty*dish['price']}")
    total = f"Total ₹{order['total']} · {order['payment']}"
    link = "https://twiggy-genie-9ppt.onrender.com/"
    note = "Demo order only. No payment or delivery will take place."
    subject = f"Twiggy Genie · {oid} confirmed"
    plain = "\n".join(
        [
            subject,
            *items,
            total,
            "Sign in and open Orders to track your order at " + link,
            note,
        ]
    )
    rows = "".join(
        f'<p style="padding:10px 0;border-bottom:1px solid #eee">{escape(line)}</p>'
        for line in items
    )
    html = f"""<div style="background:#fff5ea;padding:24px;font:16px Arial;color:#29221c">
    <div style="max-width:520px;margin:auto;background:white;padding:24px;border-radius:20px">
    <strong style="color:#c83a16;font-size:22px">Twiggy Genie</strong>
    <h2>Order confirmed</h2><p>{escape(oid)}</p>{rows}
    <p><b>{escape(total)}</b></p>
    <p>Sign in and open Orders to see your live status.</p>
    <a style="display:inline-block;background:#c83a16;color:white;padding:12px 16px;border-radius:10px;text-decoration:none" href="{link}">Open Twiggy Genie →</a>
    <p style="font-size:13px;color:#655750">{note}</p></div></div>"""
    body = {
        "personalizations": [{"to": [{"email": email}]}],
        "from": {"name": "Twiggy Genie", "email": sender()},
        "subject": subject,
        "content": [
            {"type": "text/plain", "value": plain},
            {"type": "text/html", "value": html},
        ],
    }
    if os.getenv("SENDGRID_SANDBOX", "").lower() in ("true", "1"):
        body["mail_settings"] = {"sandbox_mode": {"enable": True}}
    return body


async def deliver(order, email):
    body = message(order, email)
    return await submit(body)


async def submit(body):
    async with httpx.AsyncClient(
        timeout=15, trust_env=False, transport=httpx.AsyncHTTPTransport(retries=1)
    ) as client:
        r = await client.post(
            "https://api.sendgrid.com/v3/mail/send",
            headers={"Authorization": "Bearer " + key()},
            json=body,
        )
        if "mail_settings" in body and r.status_code == 200:
            return "Sandbox validated · not sent"
        if r.status_code == 202:
            return "Email accepted"
        reason = ""
        raw = r.text.lower()
        if "verified sender" in raw or "sender identity" in raw:
            reason = "verify MAIL_FROM in SendGrid"
        elif "credits" in raw or r.status_code == 429:
            reason = "sending limit reached"
        elif "ip address" in raw:
            reason = "SendGrid IP restriction"
        elif r.status_code == 401:
            reason = "check SendGrid API key"
        elif "permission" in raw or "authorization" in raw:
            reason = "check Mail Send permission"
        elif r.status_code == 400:
            reason = "invalid email or message"
        elif r.status_code >= 500:
            reason = "provider unavailable"
        return f"Email failed (HTTP {r.status_code})" + (
            " · " + reason if reason else ""
        )


async def validate_config():
    # Provider sandbox never dispatches. Never log addresses, key, response body or user data.
    body = {
        "personalizations": [{"to": [{"email": "check@example.com"}]}],
        "from": {"email": sender(), "name": "Twiggy Genie"},
        "subject": "Configuration check",
        "content": [{"type": "text/plain", "value": "Validation only"}],
        "mail_settings": {"sandbox_mode": {"enable": True}},
    }
    try:
        result = await submit(body)
    except (httpx.HTTPError, ValueError) as e:
        result = type(e).__name__
    logging.warning("Twiggy mail sandbox: %s", result)


async def worker():
    import time, json, sqlite3

    if configured() and os.getenv("RENDER") == "true":
        await validate_config()
    while True:
        await asyncio.sleep(2)
        if not configured():
            continue
        try:
            with closing(connect()) as c:
                rows = c.execute(
                    """SELECT u.id,u.email,j.value::text FROM users u CROSS JOIN LATERAL jsonb_each(u.state::jsonb->'orders') j WHERE u.email IS NOT NULL AND j.value->'receipt'->>'email_status'='Queued' LIMIT 12"""
                    if pool
                    else """SELECT u.id,u.email,j.value FROM users u,json_each(u.state,'$.orders') j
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
                    except (httpx.HTTPError, ValueError, KeyError) as exc:
                        status = "Email failed · " + type(exc).__name__
                    if status.startswith("Email failed"):
                        logging.warning("Twiggy receipt: %s", status)
                    with state(True) as s:
                        s["orders"][receipt["order_id"]]["receipt"][
                            "email_status"
                        ] = status
                finally:
                    uid.reset(token)
        except (sqlite3.Error, psycopg.Error):
            continue
