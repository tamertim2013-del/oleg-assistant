# Windows smoke test — 2026-12-26

## Environment

- Device: Shishkin_TN
- OS: Windows 11, build 10.0.26300
- Python: 3.12.10
- CPU: Intel Core i7-10750H, 6 cores / 12 logical processors
- GPU: NVIDIA GeForce RTX 2060, 6144 MiB VRAM
- NVIDIA driver: 591.86
- Ollama: 0.40.24
- Git: 2.54.0.windows.1

## Project checkout

The active branch `chatgpt/oleg-research-2026-12-26` was cloned into `D:\OpenAI\oleg_chatgpt`.

The legacy project `D:\OpenAI\oleg_4_2` was not modified. A dedicated Python 3.12 virtual environment was created at `D:\OpenAI\oleg_chatgpt\.venv`.

## Test results

Command:

```powershell
.\.venv\Scripts\python.exe -m pytest -q .\oleg_core\tests
```

Result after local formatting and lint fixes:

```
52 passed in 1.26s
```

Ruff check on all files changed for phases 6A–6C passed:

```
All checks passed!
```

A full-repository Ruff run still reports older style issues in untouched files. Those were intentionally not mass-reformatted as part of this hardware smoke test.

## Real hardware telemetry

The production Windows and NVIDIA probes were run on the actual machine, not mocks.

| Metric | Observed value |
|---|---:|
| Physical RAM total | 16,257 MiB |
| RAM available during sample | 6,187 MiB |
| GPU VRAM total | 6,144 MiB |
| GPU VRAM available during sample | 4,470 MiB |
| Logical CPU count | 12 |
| CPU utilization sample | 17.6% |
| Health status | healthy |
| Scheduler RAM budget after reserve | 4,145 MiB |
| Scheduler VRAM budget after reserve | 3,958 MiB |
| Scheduler CPU slots | 11 |

The CPU utilization was computed from two Windows `GetSystemTimes` samples separated by approximately 1.2 seconds. The first sample had no percentage because no previous sample existed.

## Ollama

- Local Ollama server responded.
- Installed model catalog was enumerated.
- `ollama ps` returned no currently loaded models at the time of inspection.
- A POST to `/api/chat` with an empty messages array and `keep_alive: 0` returned `done: true` and `done_reason: unload`.
- `/api/ps` confirmed that no models remained loaded. Since no model was loaded before this call, this validates the unload endpoint response but not eviction of an actively loaded model.

## Conclusion

**Windows hardware telemetry: PASS.** RAM, NVIDIA VRAM and CPU probes work on the target PC. The hardware monitor produced a healthy state and updated the resource scheduler budget.

**Windows automated tests: PASS (52/52).**

**Actual loaded-model eviction under memory pressure: NOT YET TESTED.** The next phase will validate keep-alive, loaded-model inspection and safe unload behavior using a small local model, then add automated coverage for the lifecycle manager.
