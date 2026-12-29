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

The configured budget is an application policy, **not a live hardware probe**. The Windows
hardware monitor measures available system RAM and NVIDIA VRAM and updates the budget.
Model sizes are estimates, not guarantees.

## Cross-process model protection (optional)

When more than one Oleg process can use the same local Ollama server, configure a shared
SQLite lease store and pass its registry to the provider:

```python
from pathlib import Path

from oleg_core import ModelActivityRegistry, ModelCoordinationStore, OllamaProvider

coordination = ModelCoordinationStore(
    Path(app_data_dir) / "runtime" / "model-coordination.sqlite3"
)
activity = ModelActivityRegistry(
    coordination_store=coordination,
    lease_ttl_seconds=120,
)
provider = OllamaProvider(activity_registry=activity)
```

Every cooperating process must use the same local database path. Active leases are renewed
while a request is running and expire after a crash. Lifecycle eviction acquires an atomic
per-model fence only when no active lease exists; new requests wait until eviction finishes.
Coordination database failures fail closed.

This protects models from eviction by another cooperating Oleg process. It does not yet
serialize all generations across processes, share RAM/VRAM reservations, or observe direct
Ollama clients that bypass Oleg. Keep the SQLite file on a local disk, not a network share
or cloud-synced folder. Windows multi-process acceptance and desktop composition-root
wiring are still required before enabling this by default.


## Cross-process resource reservations (optional)

For multiple Oleg processes on the same Windows machine, wrap the local manager with
`CoordinatedResourceManager`. Every process must use the same local SQLite database path:

```python
from pathlib import Path

from oleg_core import (
    CoordinatedResourceManager,
    ResourceBudget,
    ResourceManager,
    SharedResourceStore,
)

database = Path(app_data_dir) / "runtime" / "resource-coordination.sqlite3"
local = ResourceManager(ResourceBudget(ram_mb=6000, vram_mb=5000, cpu_slots=8))
resources = CoordinatedResourceManager(
    local,
    SharedResourceStore(database),
    lease_ttl_seconds=120,
)
```

The adapter keeps both local and shared reservations. Shared reservations use an atomic
SQLite transaction, priority ordering with FIFO tie-breaking, expiring leases and heartbeat
renewal. The shared snapshot includes resources held by other cooperating Oleg processes.
Hardware monitor budget updates are propagated to the shared store.

Use a single consistent hardware telemetry configuration per PC. The current implementation
uses last-writer-wins budget updates, so multiple monitors with inconsistent reserve settings
can overwrite each other's budget. The desktop composition root should centralize telemetry
publication. Direct Ollama clients and unrelated applications are outside this reservation
system; external applications can still consume memory after a hardware sample. Keep the
SQLite database on a local disk, never on a network share or cloud-synced folder.
