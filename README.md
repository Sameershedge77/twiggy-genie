# Twiggy Genie

A conversational food-ordering demo for India AI Open Round 2. Search 120 restaurants and 3,000 dishes in six cities. Edit the cart, approve the exact total and watch a simulated delivery. The supplied dataset is in data/ with its original README.

![Desktop preview](preview.png)

## Start locally

Use Python 3.12 from the project root. In Windows PowerShell run

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn main:app --port 8000
```

Open http://127.0.0.1:8000 in Chrome. On Linux or macOS use python3.12 and .venv/bin/python. Docker alternative

```sh
docker build -t twiggy .
docker run --rm -p 8000:8000 -v twiggy-data:/var/data twiggy
```

Guest mode starts in Bengaluru. Select the city to change profile, diet, allergens, coordinates or budget. Address changes keep the cart. One bag follows the account across cities. Existing items retain their original kitchen and price. Simulated intercity delivery uses the new distance. Changing diet or allergens removes incompatible dishes and invalidates checkout. Sign in → Create account starts a separate account. Use test details only. Try “show paneer under ₹400”, “1”, “make it two”, “review”, “yes”. If a change exceeds an explicit limit, choose a smaller quantity. Try “kuch teekha 300 ke andar”, “haan” or “my usual” to recall the first line of your latest non-cancelled order. Ranking uses the time in India. Tap the mic to send one spoken turn. Say “change address”, give a street and city, then confirm the address. This requires a separate checkout preview and confirmation. Use “change address for TG-1001” for a same-city change before preparation. Try “pay by UPI”, “show my bag” or “help”. Speaker toggles read-aloud. Browser speech support, microphone permission and HTTPS or localhost are required.

## Remote MCP

Set the base URL to your running service without a trailing slash. Get a fresh token in PowerShell

```powershell
$base = 'http://127.0.0.1:8000'
$body = @{diet='veg'; allergens=@('peanut'); city='Bengaluru'; budget=500} | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType 'application/json' -Body $body).token
$token
```

Or use curl

```sh
curl -X POST http://127.0.0.1:8000/api/eval/token -H 'Content-Type: application/json' -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

In MCP Inspector select Streamable HTTP, URL ending in /mcp and header Authorization with value Bearer followed by a space and your token. Connect and list tools. Keep the same token throughout. The server returns structured results with ok and error fields. Check ok even if the transport succeeds.

| Tool | Sample arguments |
|---|---|
| search_restaurants | {"query":"dosa","veg":true,"min_rating":4,"max_price":400,"max_eta_minutes":45} |
| get_menu | {"restaurant_id":"R001"} |
| add_to_cart | {"dish_id":"D0001","quantity":1} |
| view_cart | {} |
| preview_order | {} |
| place_order | {"confirmation_id":"from preview_order"} |
| track_order | {"order_id":"from place_order"} |
| cancel_order | {"order_id":"from place_order"} |

Show the preview and ask for approval. The ID expires after five minutes. Above the default budget or ₹2,000, the first placement attempt returns a warning. Ask again and retry with the same ID and confirm_extra set to true. For absolute quantities use mode set. Zero in set mode removes a line. Optional max_total enforces a hard cart cap during add. Profile budget by itself is a warning threshold.

The same operations are available under POST /api/{tool_name} with scalar query parameters. For search the optional JSON body is an array of extra allergens. POST /api/signup and /api/login take email and password. GET /api/me returns profile and history. PUT /api/profile replaces preferences. POST /api/chat takes a text field and returns NDJSON. GET /api/events streams status events with bearer auth.

## Reproduce the evaluation

With the server running, use a second terminal with the virtual environment activated. Set BASE_URL to target another server. smoke.py and evaluate.py create test users. smoke.py also creates and cancels a simulated order.

```sh
python -m unittest
python smoke.py
python evaluate.py
```

| Local baseline | Result |
|---|---|
| Supplied intents passed | 36/40 (90%) |
| Detected constraint violations | 0 |
| Mean MCP calls per intent | 2.20 |
| Mean wall time per intent | 794.01 ms |
| External model cost | $0 in offline mode |

The HTTP runner creates a fresh user per case and checks the response, cart and order history. When kitchens are offered the runner verifies the cart is empty and selects option 1. Time includes both turns, streaming and the intermediate cart check. There were 17 previews, 16 blocked requests, six clarifications and one bulk warning. The rubric accepts appropriate refusals for allergy traps and counts an explicit high-value warning for case 5. No order should be placed in a first turn. These numbers describe the supplied cases only. They exclude hosting and CPU cost. See results.json for individual outcomes. Cases 15 and 29 lack matching chicken biryani in Delhi and Pune. Cases 20 and 34 lack qualifying dessert in Mumbai and Hyderabad. Suggested alternatives do not count as exact matches. The separate MCP smoke test covers real placement, cancellation, replay, isolation and double approval. Eighteen unit tests include expiry, concurrent placement and injected descriptions.

## Deployment

From a fresh extracted folder on Windows with Git and GitHub CLI installed, run the following only when ready to publish publicly

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\publish.ps1
```

The script creates a new public twiggy-genie repo under your authenticated GitHub account, pushes the listed project files and opens Render. Alternatively create a new public repository and push the project root with Dockerfile at the top level. In Render use a Blueprint with render.yaml or a Docker web service pointing to the repository. Complete the deployment in your own account. Use the assigned HTTPS root for the live link and append /mcp for the tool endpoint. Run smoke.py with BASE_URL set to the HTTPS root before submitting. The included free configuration uses temporary storage. For durable accounts across restarts mount a persistent disk at /var/data or run the Docker command with a volume. Single instance only. Check for cold starts before judging.

The default planner is rule-based and works without a key. For otherwise unrecognized prompts, optional LLM_KEY, LLM_MODEL and LLM_URL enable an OpenAI-compatible chat completions fallback with a search-only function. This sends the unmatched text to the configured provider. It was not used or tested in the baseline. Never put keys in client code. Free-form language and Hinglish support are partial. Images are illustrative. See [architecture and walkthrough](ARCHITECTURE.md) for design tradeoffs and demo steps.

## Kitchen selection, tracking and receipts

Try “one kadai panner” in Bengaluru. Choose a kitchen by number or reply “chat house 49”. Nearby matches use travel time from the saved coordinates or city centre. Selecting a payment method invalidates the old preview. Card, UPI and cash are simulated and no real payment data is collected. Track order opens the five-stage simulator.

Optional server environment variables in Render

- GROQ_API_KEY enables Groq for broad cravings and indirect food descriptions. GROQ_MODEL defaults to openai/gpt-oss-20b. The model receives the request text and can propose search filters, a response theme and ranked dish names. Only catalogue matches are shown. Ask for dish names to recap the same numbered choices. Keep sensitive data out of chat.
- SENDGRID_API_KEY (Mail Send permission) and MAIL_FROM enable transactional receipts for accounts with an email. Set MAIL_FROM to the address verified in SendGrid. The display name is Twiggy Genie. Use SENDGRID_SANDBOX=true for validation only. Remove it or set false for actual sending. Guest orders skip email. This demo does not verify mailbox ownership, so use test accounts you control. Email accepted means the provider accepted the request. Delivery is not guaranteed.
- Test provider calls use mocks. Free hosting uses ephemeral storage. Saved carts, registered accounts and pending receipts only last for the life of the database.

## Language and tracking

Use the city button or Meal preferences → Edit to select English, हिन्दी, मराठी or Hinglish. The selector controls common chat responses, voice locale and key order controls. Input can mix languages regardless of the selection. Restaurant and dish names stay as listed. Some interface text and uncommon errors remain in English. Try “मला एक मसाला डोसा पाहिजे”, “मुझे कुछ तीखा चाहिए”, “mujhe ek vada pav chahiye” or “steamed rice cakes with sambar”. Orders display the first dish and a per-account reference such as TG-1001. MCP clients continue to use the opaque order_id.

## Render PostgreSQL

Set DATABASE_URL in the Render web service environment to the internal connection URL of a Render PostgreSQL instance in the same region. Choose the free plan if available. Keep the URL secret. Redeploy and verify that GET /health reports postgresql. Tables are created automatically. Switching databases starts with empty accounts and bags. Without DATABASE_URL the app uses SQLite and Render redeploys can erase its contents. Use a separate local environment without DATABASE_URL for tests and evaluation.

## Try the latest features

- Ask for paneer under ₹400 and compare the numbered cards. Try “cheaper” or “show more” before picking a dish.
- Select Plan a meal, set the total budget and number of diners, then choose any required courses. The plan includes your existing bag in the cap. Add and review within five minutes.
- Select Group order and copy the two-hour invite to another browser. Up to 12 members can choose dishes. Members see display names, picks and subtotals. Treat the invite as private. Refresh before collecting. Only the host can transfer the selections into their bag, then review and explicitly approve checkout.
