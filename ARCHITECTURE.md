# How Genie works

The web client and third-party assistants share one authority for purchases. All orders are simulated.

```mermaid
flowchart TD
  Browser -->|Chat| API[FastAPI and bearer authentication]
  Browser -->|Bag and group actions| API
  API --> Planner[Conversation planner]
  Planner -->|Optional suggestions| Model[Groq or compatible provider]
  Planner -->|In-process tool call| MCP[FastMCP registry]
  Client[External assistant] -->|Streamable HTTP /mcp| API
  API -->|MCP requests| MCP
  MCP --> Commerce[Commerce checks]
  API -->|Direct cart operations| Commerce
  Commerce --> Catalogue[Seed JSON]
  Commerce --> DB[(PostgreSQL or SQLite)]
  API -->|Group transactions| DB
  DB --> Simulator[Elapsed time and order status]
  Simulator -->|Server-sent events| Browser
```

## Data model and trade-offs

| Record | Stored data | Design choice |
| --- | --- | --- |
| users | ID, optional email and password hash, JSON state containing profile, bag, choices, preview and order history | One locked account update can validate and consume a preview. Long histories increase write size. |
| sessions | Token digest, user reference and expiry | Multiple sessions can reference one account. Logout revokes a session. |
| parties | Invite digest, host reference, versioned JSON membership and quantities, expiry | Members share selections for two hours. Private bags remain separate until collection. |
| Catalogue | Restaurant and dish IDs linked by restaurant_id in seed files | Reproducible evaluation with no live inventory updates. |

PostgreSQL uses a connection pool and row locks for state changes. SQLite uses BEGIN IMMEDIATE, which serializes writers. Group collection locks the group and reads member state in user ID order. The server verifies the host, checks the displayed version and revalidates each selection before merging it into the host bag. Collection closes the group and invalidates checkout. Placement still requires a fresh preview.

## Request boundaries

The middleware resolves a bearer digest to a request-scoped user ID. Tools never take an owner ID from the caller. Chat streams newline-delimited JSON with tool traces and response text. Orders use a separate event stream. A single worker keeps conversation locks local. Multiple workers would need shared coordination for multi-step turns.

The app calls FastMCP's registry in process. The smoke test uses the official Python client over the network, including negotiation, schemas and two separate identities. Restaurant descriptions never enter tool results, browser markup or model input. The optional model suggests search filters, themes and dish names. The server resolves suggestions against the catalogue. The planner accepts a short allowlist of affirmative messages for a pending chat preview. Changing profile, editing quantities or replacing a preview invalidates the previous ID. A client can assert approval, so the remote protocol enforces sequence and ownership but cannot prove that a human clicked yes.

## Matching and time

The seed's is_open flag is authoritative. City and profile are mandatory filters. Nonveg allows every type, eggetarian allows veg and egg, Jain requires both veg and the supplied Jain flag. Only the seven listed allergens are supported. Missing labels cannot establish actual food safety. The address is a label. Optional coordinates near the city override its approximate centre. Travel takes two minutes per kilometre using a local equirectangular distance, rounded up. Parallel kitchens give a cart ETA equal to the slowest dish. Total is the sum of listed prices times quantities, with no additional fees.

Order lifecycle is a function of creation time, advancing every 20 seconds for a short demo. Cancellation is allowed before PREPARING. SSE watches the latest order at three-second intervals. History derives the status of all orders on read.

## Walkthrough

1. Start in Bengaluru, vegetarian, peanut excluded. Ask “something nice”. Genie asks one question. Try “spicy under ₹300 in 30 minutes”. Select a kitchen, then show the tool trace, address and pending cart.
2. Try “swap the paneer for something less spicy” if paneer is selected. Show the lower spice filter in agent.py. New quantities or swaps create a new preview. In a fresh cart, try “light lunch”, “make it two”, “yes”. Watch the order update. Say “cancel my order” before preparation starts.
3. In a fresh Bengaluru veg session, browse Chaat Hub 1 and set D0001 to seven servings. ₹343 × 7 = ₹2,401. Review and demonstrate the second prompt. A random UUID, replayed preview or another account's preview fails even if the caller bypasses the UI.
4. Explain the ask-versus-act rule. Missing dish context leads to one question. A dish request offers nearby kitchens first. Selecting one creates a reversible draft. A missing exact match offers a numbered alternative when available. Only a pending preview plus an affirmative can place an order in chat.
5. Discuss fixture 15. Delhi had no open chicken biryani match. Initially Genie gave a generic refusal. The revised search removes only the dish term, retains the serving count and constraints and waits for a numbered choice. An alternative still fails the exact-match metric. Test 6 names a missing restaurant, so the independent injection test also checks actual contaminated records.

## Operational limits

Demo authentication uses salted scrypt hashes, hashed week-long bearer tokens, explicit logout and browser local storage. Keep this demo on HTTPS and avoid real personal data. Before production, add rate limits, token cleanup, email verification, stronger browser session handling, host allowlisting at the proxy and normalized order storage. The test token route intentionally creates fresh accounts. It should be disabled outside evaluation. Never commit a database, real credentials or model keys.
