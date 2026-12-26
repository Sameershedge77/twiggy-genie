# Twiggy Genie

A conversational food-ordering demo for India AI Open Round 2. Search 120 restaurants and 3,000 dishes in six cities. Edit the cart, approve the exact total and watch a simulated delivery. The supplied dataset is in data/ with its original README.

[Open Genie](https://twiggy-genie-9ppt.onrender.com/) · [Check storage](https://twiggy-genie-9ppt.onrender.com/health) · [Architecture and walkthrough](ARCHITECTURE.md)

## Test access

Open the live app in a private window. It creates an isolated guest session automatically. No shared credentials or API keys are needed. Use fictional delivery details. To test account history, choose Sign in → Create account with an email you control and a unique test password of at least eight characters. The new account has its own bag.

Try “show paneer under ₹400” in Bengaluru, select a kitchen and review the bag. Say “yes” only to simulate placement. To test group ordering, open an invite in a second browser profile. Only the host can collect the shared selections.

For an external assistant, use Streamable HTTP at `https://twiggy-genie-9ppt.onrender.com/mcp`. Obtain a fresh bearer token from the same host using the [token examples](#remote-mcp). Keep each token private.

## Feature status

| Flow | Status and limits |
| --- | --- |
| Search and recommendations | Implemented across six cities using the supplied catalogue. Availability, prices and travel estimates are simulated. |
| Chat and voice | English, Hindi, Marathi and Hinglish are supported to varying degrees. Speech depends on browser support and permissions. |
| Budget planning | Includes the existing bag and plans for 1–12 diners. A proposed meal expires after five minutes. |
| Shared bag | Implemented. Local tests cover host access, stale totals and duplicate collection. Members refresh manually. |
| Checkout and tracking | Eight MCP tools, explicit approval, extra confirmation above budget or ₹2,000 and simulated status events. No charges or real delivery. |
| Persistence and receipts | PostgreSQL on Render or SQLite locally. Email is optional. Guest orders skip receipts. |

## Configuration

[.env.example](.env.example) lists optional settings with blank credentials. Local Python reads the process environment. It does not load a file automatically. For Docker, copy the template to a private .env file and pass `--env-file .env` to docker run. Leave DATABASE_URL blank for local SQLite. Keep provider keys on the server. Set BASE_URL in the test runner's shell separately.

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

For the deployed service replace http://127.0.0.1:8000 with https://twiggy-genie-9ppt.onrender.com in either example. Get a fresh token in PowerShell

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

## AI usage log

| Stage | Assistance | Verification and limits |
| --- | --- | --- |
| Dec 25 · Initial build | ChatGPT with Codex helped interpret the brief, implement the FastAPI service, MCP tools and web interface, and draft tests and documentation. AI-generated food imagery illustrates the interface. | The supplied JSON files determine dish names, prices and dietary labels. Images do not establish ingredients. |
| Dec 26 · Iteration | Codex helped refine multilingual turns, checkout checks, PostgreSQL support, shared bags and meal planning. It also assisted with the GitHub and Render deployment. | A vague request initially received a generic fallback. The revised response asks about dish, cuisine, spice or budget. The offline evaluation passed 36 of 40 cases with zero detected constraint violations. |
| Runtime | Optional Groq or compatible model calls suggest filters and dish names for some requests. The local planner also works without a provider key. | Catalogue matching and commerce checks run in Python. The model cannot authorize checkout. The published baseline ran without paid model calls. |

## Deployment

Deploy the root Dockerfile as a single Render web service. Set server secrets in the Render environment. Check GET /health after deployment and run smoke.py against a disposable test environment. The free service can take time to wake up. The current free PostgreSQL instance expires January 25, 2027. Migrate or extend it before expiry to retain data and keep the service available.

## Kitchen selection, tracking and receipts

Try “one kadai panner” in Bengaluru. Choose a kitchen by number or reply “chat house 49”. Nearby matches use travel time from the saved coordinates or city centre. Selecting a payment method invalidates the old preview. Card, UPI and cash are simulated and no real payment data is collected. Track order opens the five-stage simulator.

Optional server environment variables in Render

- GROQ_API_KEY enables Groq for broad cravings and indirect food descriptions. GROQ_MODEL defaults to openai/gpt-oss-20b. The model receives the request text and can propose search filters, a response theme and ranked dish names. Only catalogue matches are shown. Ask for dish names to recap the same numbered choices. Keep sensitive data out of chat.
- SENDGRID_API_KEY (Mail Send permission) and MAIL_FROM enable transactional receipts for accounts with an email. Set MAIL_FROM to the address verified in SendGrid. The display name is Twiggy Genie. Use SENDGRID_SANDBOX=true for validation only. Remove it or set false for actual sending. Guest orders skip email. This demo does not verify mailbox ownership, so use test accounts you control. Email accepted means the provider accepted the request. Delivery is not guaranteed.
- Test provider calls use mocks. Local files on the free web service are ephemeral. Saved carts, registered accounts and pending receipts only last for the life of the database.

## Language and tracking

Use the city button or Meal preferences → Edit to select English, हिन्दी, मराठी or Hinglish. The selector controls common chat responses, voice locale and key order controls. Input can mix languages regardless of the selection. Restaurant and dish names stay as listed. Some interface text and uncommon errors remain in English. Try “मला एक मसाला डोसा पाहिजे”, “मुझे कुछ तीखा चाहिए”, “mujhe ek vada pav chahiye” or “steamed rice cakes with sambar”. Orders display the first dish and a per-account reference such as TG-1001. MCP clients continue to use the opaque order_id.

## Render PostgreSQL

Set DATABASE_URL in the Render web service environment to the internal connection URL of a Render PostgreSQL instance in the same region. Choose the free plan if available. Keep the URL secret. Redeploy and verify that GET /health reports postgresql. Tables are created automatically. Switching databases starts with empty accounts and bags. Without DATABASE_URL the app uses SQLite and Render redeploys can erase its contents. Use a separate local environment without DATABASE_URL for tests and evaluation.

## Try the latest features

- Ask for paneer under ₹400 and compare the numbered cards. Try “cheaper” or “show more” before picking a dish.
- Select Plan a meal, set the total budget and number of diners, then choose any required courses. The plan includes your existing bag in the cap. Add and review within five minutes.
- Select Group order and copy the two-hour invite to another browser. Up to 12 members can choose dishes. Members see display names, picks and subtotals. Treat the invite as private. Refresh before collecting. Only the host can transfer the selections into their bag, then review and explicitly approve checkout.
