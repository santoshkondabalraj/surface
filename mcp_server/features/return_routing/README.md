# Return routing

One MCP tool, `route_return_or_order`, that decides:

- **Inbound (return):** which store should receive a returned item.
- **Outbound (order):** which store should ship an item to the customer.
- **Exchange:** both.

The assistant is the only AI that talks to users. The orchestrator and the two sub-agents are plain Python. Demand comes from a TimesFM forecast made once, beforehand.

## Files

| File | What it does |
|---|---|
| `tool.py` | The MCP tool the assistant calls |
| `route_return_or_order_prompt.md` | How an assistant should call the tool and explain its result. Loaded into Orbiter's chat prompt; give it to Foundry / UiPath to add to their agent instructions |
| `orchestrator.py` | Fills details from the order, applies business rules, calls the sub-agents |
| `inbound.py` | Sub-agent 1: eligibility (WOS below target, demand at least the minimum), then score = 0.6X + 0.4Y |
| `outbound.py` | Sub-agent 2: keeps 0.5 weeks of stock after shipping, then fastest, then cheapest |
| `data_files.py` | The only code that reads files; maps columns through `settings.yaml` |
| `settings.yaml` | Every business value and column name |
| `forecast.py` | Runs TimesFM 2.5 on `data/sales.csv` and writes `data/forecasts.csv` |
| `data/` | Demo data: sales, stock, forecasts, stores, shipping, orders, customers, restock plans |

## Commands (run from `mcp_server`)

```powershell
# 1. Forecast (once; the first run downloads the model, about 1 GB)
.venv\Scripts\python.exe -m pip install -r features\return_routing\requirements-forecast.txt
.venv\Scripts\python.exe -m features.return_routing.forecast

# 2. Tests
.venv\Scripts\python.exe -m unittest discover -s features/return_routing/tests -t . -v
```

Switch the feature off with the environment variable `FEATURE_RETURN_ROUTING=false`.
