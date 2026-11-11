# Return Routing

## What it does

When a customer **returns** an item, or an item must be **shipped**, this feature recommends
which store to use.

| Request | Question it answers |
|---|---|
| Return | Which store should get the returned item? |
| Order | Which store should ship the item to the customer? |
| Exchange | Both: where the old size goes, and who ships the new size |

It is one MCP tool, `route_return_or_order`, inside the Orbiter MCP server. Any AI assistant
connected to Orbiter (our website chat, Azure Foundry, UiPath) can use it.
The decision is made by plain Python math, not by the AI. The AI only explains the result.

---

## End-to-end flow (one example)

> **User:** "Anna wants to swap the T-shirt from order 10045 for a large."

### Step 1 - The AI calls the tool  (`tool.py`)

The AI understands the question and calls the tool.

- **Input:** `type = exchange`, `order_id = 10045`, `order_size = "Large"`
- **What it does:** passes the inputs to the orchestrator.
- **Output:** whatever the orchestrator returns (Step 6), or an error such as
  *"Which size should be shipped?"* so the AI can ask the user.

### Step 2 - Read the data  (`data_files.py`)

- **Input:** nothing; it reads the files in `data/`.
- **What it does:** loads every CSV into quick lookups.
- **Output:** answers to simple questions, for example:
  - stock of Blue T-shirt M in New York -> **12**
  - weekly demand of Blue T-shirt M in New York -> **26.76**
  - shipping from Boston to ZIP 19341 -> **2 days, $6**

### Step 3 - Fill in the details  (`orchestrator.py`)

The user only gave an order number and "Large". The orchestrator finds the rest.

- **Input:** `order 10045`, `"Large"`
- **What it does:**
  - "Large" -> **L**
  - order 10045 (`orders.csv`) -> **Blue T-shirt, size M, customer C-221**
  - customer C-221 (`customers.csv`) -> **Anna Lee, Exton PA, ZIP 19341**
- **Output:** return **M**, ship **L**, to ZIP **19341**

### Step 4 - Return: which store gets the M?  (`orchestrator.py` -> `inbound.py`)

- **Input:** each store's stock and weekly demand for Blue T-shirt M

  | Store | Stock | Sells / week |
  |---|---|---|
  | New York | 12 | 26.76 |
  | Boston | 25 | 16.21 |
  | Phoenix | 30 | 10.84 |
  | Philadelphia | 8 | 6.52 |

- **What it does:**
  1. **Business rules** (orchestrator): Philadelphia doesn't accept returns -> skip.
     A store with a restock arriving within 7 days would also be skipped.
  2. **How long stock lasts** (inbound) - weeks of supply:
     `WOS = stock / weekly demand`
     - New York 12 / 26.76 = 0.45 weeks (about 3.1 days)
     - Boston 25 / 16.21 = 1.54 weeks (about 10.8 days)
     - Phoenix 30 / 10.84 = 2.77 weeks (about 19 days)
  3. **Filter** (inbound): skip a store that already has the target (2 weeks) or more,
     or sells fewer than 2 a week -> Phoenix skipped.
  4. **Score** (inbound) the stores left:
     ```
     X (demand) = store's demand / highest demand of all stores
     Y (need)   = (target - WOS) / target
     score      = 0.6 x X + 0.4 x Y
     ```
     - New York: X = 1.00, Y = (2 - 0.45) / 2 = 0.78 -> **0.91**
     - Boston: X = 0.61, Y = (2 - 1.54) / 2 = 0.23 -> **0.46**
- **Output:** return the M to **New York**.

### Step 5 - Order: which store ships the L?  (`orchestrator.py` -> `outbound.py`)

- **Input:** each store's stock, weekly demand and shipping to ZIP 19341 for Blue T-shirt L

  | Store | Stock | Sells / week | Ships? | To 19341 |
  |---|---|---|---|---|
  | New York | 4 | 26.73 | yes | 1 day, $5 |
  | Boston | 20 | 17.11 | yes | 2 days, $6 |
  | Phoenix | 35 | 8.81 | yes | 5 days, $12 |
  | Philadelphia | 7 | 8.96 | **no** | 1 day, $4 |

- **What it does:**
  1. **Stock left after sending one:** `(stock - 1) / weekly demand`
     - New York (4 - 1) / 26.73 = about 19 hours
     - Boston (20 - 1) / 17.11 = about 7.8 days
  2. **Filter:** skip a store that doesn't ship (Philadelphia), is out of stock, has no
     shipping rate, or would keep less than 3.5 days after shipping (New York).
  3. **Sort** the rest: fastest first, then cheapest -> Boston (2 days) beats Phoenix (5 days).
- **Output:** ship the L from **Boston**.

### Step 6 - Combine and answer  (`orchestrator.py` -> AI)

- **What it does:** joins both decisions, checks they don't clash, rounds the numbers.
- **Output to the AI:** item, customer, `return_to = New York`, `ship_from = Boston`,
  and every store's numbers and reasons.
- The AI writes the answer, following `route_return_or_order_prompt.md`:

```
Return (size M) -> New York
- New York: 12 in stock, sells about 27 a week -> runs out in about 3.1 days
- Boston: 25 in stock, sells about 16 a week -> runs out in about 10.8 days
- Phoenix: skipped - already has about 19 days of stock
- Philadelphia: skipped - doesn't accept returns

Ship (size L) -> Boston
- Boston: 20 in stock, 2 days, $6 -> still has about 7.8 days of stock left
- Phoenix: 35 in stock, 5 days, $12 -> slower and costs more
- New York: skipped - only 4 in stock; sending one leaves about 19 hours of stock
- Philadelphia: skipped - doesn't ship to customers
```

**Other cases:**
- A **return** runs only Step 4.
- An **order** runs only Step 5.
- If no store qualifies, or the returned item is **damaged**, the answer is **WAREHOUSE**.

### Where does "weekly demand" come from?  (`forecast.py`, run beforehand)

`forecast.py` reads 90 days of daily sales (`sales.csv`), uses the TimesFM model to predict the
next 7 days for each store + item + size, adds the 7 days together, and saves the result in
`forecasts.csv`. It runs once before the demo, not on every question.

---

## Files

| File | Purpose |
|---|---|
| `tool.py` | The MCP tool the AI calls (Step 1) |
| `data_files.py` | Reads the CSVs; the only file that touches data (Step 2) |
| `orchestrator.py` | Fills in details, applies business rules, calls inbound/outbound, combines the answer (Steps 3-6) |
| `inbound.py` | Math for returns: WOS, filter, score (Step 4) |
| `outbound.py` | Math for orders: stock left, filter, fastest then cheapest (Step 5) |
| `forecast.py` | Makes `forecasts.csv` with TimesFM (run beforehand) |
| `settings.yaml` | All the numbers (2-week target, 0.6 / 0.4, 7 days, 3.5 days) and CSV column names |
| `settings.py` | Reads `settings.yaml` on every request, so edits apply without a restart |
| `route_return_or_order_prompt.md` | How the AI should word the answer; Foundry and UiPath can reuse it |
| `__init__.py` | Plugs the feature into Orbiter (`server.py` calls it) |
| `data/` | Demo CSVs: sales, forecasts, stock, stores, shipping, orders, customers, restock plans |
| `tests/` | Automated tests |
| `TEST_QUESTIONS.txt` | Questions to try in chat, with the expected answers |
| `requirements-forecast.txt` | Extra packages for `forecast.py` only |

---

## Commands (run from `mcp_server`)

```powershell
# Run the tests
.venv\Scripts\python.exe -m unittest discover -s features/return_routing/tests -t . -v

# Re-make the forecast (only if sales.csv changes; first run downloads the model, about 1 GB)
.venv\Scripts\python.exe -m pip install -r features\return_routing\requirements-forecast.txt
.venv\Scripts\python.exe -m features.return_routing.forecast
```

## Good to know

- **Turn it off:** set `FEATURE_RETURN_ROUTING=false`.
- **Access:** users need the Keycloak role `tool:route_return_or_order` (or `tool:*`).
- **Change rules:** edit `settings.yaml`, not the code.
- **Change demo data:** edit the CSVs. In AKS the CSVs are inside the image, so rebuild and redeploy.
- **Real data later:** only `data_files.py` changes (database or API instead of CSVs).
