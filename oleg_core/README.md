# Oleg Core

Python 3.12+ foundation for the local-first Oleg assistant.

## Development

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -q
```

## Resource scheduling

`ResourceManager` provides FIFO reservations for RAM, VRAM and CPU slots. Workloads
declare estimated requirements and hold a lease while using the resource. Leases release
capacity on normal exit, exceptions and cancellation.

The configured budget is an application policy, **not a live hardware probe**. A Windows
telemetry adapter must measure available system RAM and NVIDIA VRAM and update policy
before Oleg can make hardware-aware decisions. Model sizes are estimates, not guarantees.
