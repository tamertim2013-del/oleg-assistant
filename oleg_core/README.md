# Oleg Core

Stage 1 establishes the tested foundation: typed domain models, an asynchronous event bus, a persistent SQLite task lifecycle, and a fail-closed capability/risk policy evaluator.

## Development

Python 3.12+

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
pytest -q
```

This stage deliberately does not execute external tools. Tool execution and approval persistence are later stages.
