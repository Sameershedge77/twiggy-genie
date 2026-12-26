# How Genie works

The web client and third-party assistants share one authority for purchases. All orders are simulated.

```mermaid
flowchart TD
  Browser -->|Bearer + chat| Planner
  Browser -->|Menu and cart| API
  Client[External MCP client] -->|Bearer + Streamable HTTP| MCP
  Planner -->|call_tool| MCP[FastMCP registry]
  MCP --> Commerce
  API[FastAPI] --> Commerce
  Commerce --> JSON[Seed catalogue]
  Commerce --> SQLite
  SQLite --> Simulator[Elapsed-time simulator]
  Simulator -->|SSE| Browser
```

## Request boundaries

Authentication middleware resolves the bearer digest into a request-scoped user ID. No tool accepts an owner ID. SQLite stores accounts, sessions and per-account JSON aggregates. Each aggregate contains the profile, quantities keyed by dish ID, the current preview, conversation slots and order receipts. BEGIN IMMEDIATE serializes validation and writes, including simultaneous placement attempts. This trades throughput for a simple atomic checkout. Run one worker and use persistent storage. Larger deployments should normalize order lines and move to a shared transactional database.

The app calls FastMCP's registry in process. The smoke test uses the official Python client over the network, including negotiation, schemas and two separate identities. Restaurant descriptions never enter tool results, browser markup or model input. The optional model can suggest search arguments only. The planner accepts a short allowlist of affirmative messages for a pending chat preview. Changing profile, editing quantities or replacing a preview invalidates the previous ID. A client can assert approval, so the remote protocol enforces sequence and ownership but cannot prove that a human clicked yes.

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

Demo authentication uses salted scrypt hashes, hashed week-long bearer tokens, explicit logout and browser local storage. Keep this demo on HTTPS and avoid real personal data. Before production, add rate limits, token cleanup, email verification, stronger browser session handling, host allowlisting at the proxy and a managed database. The test token route intentionally creates fresh accounts. It should be disabled outside evaluation. Never commit a database, real credentials or model keys.
