# Onomondo API reference and manual clients

This directory is a self-contained, low-level toolkit for studying and manually
validating the hosted Onomondo eSIM IoT API. The documentation is written in
Ukrainian and follows the facility order used by the upstream API reference.

## Reference

1. [eIM information](01_EIM.md)
2. [Organization eUICCs](02_EUICCS.md)
3. [Profile download orders](03_DOWNLOAD.md)
4. [Profile State Management Operations](04_PSMO.md)
5. [eIM Configuration Operations](05_ECO.md)
6. [eUICC Data Requests](06_EDR.md)
7. [eUICC master-data configuration](07_EUICC_CONFIG.md)
8. [Cross-facility operational views](08_OPERATIONS.md)

## Manual clients

[`run.sh`](run.sh) dispatches to the facility-specific Bash clients under
[`scripts/`](scripts/README.md). They intentionally expose raw request and
response shapes for controlled operator testing; they are not the production
backend interface.

```sh
onomondo-api/run.sh --help
```

State-changing commands require explicit confirmation flags, but those flags do
not make an operation intrinsically safe. Review the relevant reference section,
preserve a known working profile and use a tenant-scoped API key stored in an
ignored mode-`0600` file.

Sanitized test evidence belongs in `docs/evidence/`. Raw `*.log` files remain
local and are ignored by Git.
