# Operator tools

These CLIs are operator-side diagnostics. They are not imported by the API,
worker or device agent, and ordinary tests never contact hosted services.

## Safety classes

- `onomondo_api_inventory.py`, `onomondo_order_lookup.py` — upstream GET-only.
- `onomondo_readonly_order.py` — creates only allowlisted read-only SGP.32
  orders, then polls them.
- `onomondo_api_contract_test.py` — GETs plus deliberately rejected validation
  requests; it must not create executable work.
- `sgp32_readonly_test.py` — acceptance test through our hosted backend.
- `onomondo_completed_order_cleanup.py` — **destructive to the order record**.
  It accepts only a completed order, archives the full response to a new private
  file, and requires the literal confirmation shown by `--help`. It does not
  delete or change an eSIM profile.

Onomondo tools accept `--api-key-file`; otherwise they read
`ONOMONDO_API_KEY`, then fall back to a hidden prompt. Keep key files mode
`0600`. Generated JSON reports are also written mode `0600`.

Inspect every command before using it against production:

```sh
uv run python tools/onomondo_api_inventory.py --help
uv run python tools/onomondo_readonly_order.py --help
uv run python tools/onomondo_order_lookup.py --help
uv run python tools/onomondo_api_contract_test.py --help
uv run python tools/onomondo_completed_order_cleanup.py --help
uv run python tools/sgp32_readonly_test.py --help
```
