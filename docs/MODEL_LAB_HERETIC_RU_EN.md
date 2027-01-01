# Oleg Model Lab — Heretic evaluation / Лаборатория локальных моделей

**Status / Статус:** 🟡 Architecture accepted; implementation deferred until after Windows MVP / Архитектура принята; реализация после Windows MVP.
**Decision / Решение:** optional, isolated model-research tool; never a required Oleg runtime dependency / необязательный изолированный инструмент исследования моделей; не обязательная зависимость Олега.

## 1. Executive decision / Продуктовое решение

Heretic is a training-free model-modification toolkit. It uses model-weight transformations, configurable modifiers, scorer plugins and an optimizer to produce a separate model variant. It is not a new base LLM, chat runtime, agent, or safety system.

Oleg may offer Heretic through a future **Model Lab** capability. The primary Oleg runtime remains Ollama/local model routing. Heretic is an optional offline-capable research workflow, invoked only by an explicit user request or an explicitly enabled experiment policy.

Heretic must not delay the Windows MVP, be installed by the default setup.exe, or run automatically in the background.

## 2. Upstream and maintenance assessment / Проверка upstream

- Original project: https://github.com/p-e-w/heretic — archived by its owner on 2026-11-28; read-only.
- Community successor presented by its maintainers as the new official community repository: https://github.com/Vinay-Umrethe/heretic.
- The successor README describes the same training-free model-modification approach and CLI workflow. Its `pyproject.toml` currently identifies package `heretic-llm`, version `2.2.0.dev0`, Python `>=3.11`, and AGPL-3.0-or-later.
- The successor's claim of being the official community continuation is a publisher claim, not independently verified governance or legal succession. Re-check maintainers, release provenance, tags, commits, security policy and license before pinning any revision.
- Do not install from an unpinned `latest` package. Pin a reviewed release or commit and record hashes.

**Initial decision / Первичное решение:** PILOT for a controlled compatibility and quality evaluation; HOLD for bundling, redistributing, or shipping it with Oleg until maintenance, security and AGPL implications have been reviewed.

## 3. Intended Oleg architecture / Архитектура интеграции

```text
Oleg UI / Model Lab
       |
       v
ModelLabController (job lifecycle, checkpoints, audit)
       |
       +--> ModelCatalog (base model, format, license, hashes)
       +--> ResourcePreflight (GPU/VRAM/RAM/disk/driver/Python)
       +--> Isolated Heretic Worker (separate venv/process)
       +--> Artifact Registry (immutable source + variant + manifest)
       +--> Evaluation Harness (quality, truthfulness, safety, regression)
       |
       v
User-reviewed candidate -> optional Ollama import/registration
```

The Heretic worker must be a separate process and environment. It must not import into Oleg's main Python environment, modify Oleg application dependencies, access user documents, receive credentials, or have unrestricted network access. Network access is limited to explicitly approved model/package downloads. Model artifacts are stored outside the application installation directory.

## 4. Model and hardware compatibility / Совместимость моделей и оборудования

The user's target PC has an RTX 2060 with 6 GB VRAM and approximately 16 GB system RAM. This is a constrained pilot target, not a confirmed supported configuration.

- Start with a small, supported dense model and 4-bit processing only if the selected Heretic version and model architecture explicitly support it.
- Do not assume the currently installed Ollama tag `qwen3.5:4b` can be processed directly. Ollama commonly stores quantized GGUF artifacts; Heretic's documented workflow uses Hugging Face/Transformers model inputs. The exact source-weight acquisition, architecture support, output export, GGUF conversion and Ollama import path must be tested separately.
- A 4-bit option reduces memory pressure but can reduce model quality and does not guarantee that the optimization fits in 6 GB VRAM or 16 GB RAM.
- The upstream README reports approximately 30–40 minutes for Qwen3-4B on an RTX 3090. This is not a runtime estimate for the RTX 2060; expect materially slower execution and measure actual peak VRAM/RAM, disk use, temperature and completion time.
- Preflight must reject jobs that exceed configured resource limits and must never silently terminate Oleg's active agent or user applications.

## 5. Safe experiment profiles / Безопасные профили

Heretic's documented default behavior is refusal suppression. **Oleg must not use that default configuration as its standard profile.**

Initial Oleg experiment profiles should focus on:
1. Less sycophancy: resist agreeing with false premises; distinguish evidence from user preference.
2. Concision: reduce repetitive filler while preserving necessary detail.
3. Answer quality: improve factuality, instruction following and calibrated uncertainty.
4. Style: controlled tone and formatting without changing the product's security policy.

Every profile requires a versioned configuration, a declared objective, a held-out evaluation set and a report of regressions. A profile that increases unsafe compliance, weakens refusal behavior for disallowed requests, or damages factuality must be rejected.

Model weights are not the security boundary. Oleg's independent authorization, confirmation, tool allow-lists, data boundaries and audit controls remain enforced regardless of model output.

## 6. Required lifecycle and controls / Жизненный цикл и контроль

1. Inspect model provenance, license, architecture, format and hashes.
2. Check available disk, RAM, VRAM, GPU driver, Python and CUDA/PyTorch compatibility.
3. Show expected resource impact and required downloads; obtain explicit approval before network downloads or starting a long GPU job.
4. Snapshot source metadata and never overwrite or delete the original model.
5. Run Heretic in an isolated worker with bounded resources, logs, cancellation and resumable checkpoints where supported.
6. Save the resulting variant separately with a manifest: source model ID/revision/hash, Heretic revision, Python/PyTorch/Transformers versions, config, scorer versions, hardware, timestamps and artifact hashes.
7. Run the same baseline and candidate tests against both variants.
8. Present a side-by-side report and require explicit user approval before registering a candidate in Ollama or making it selectable as an Oleg model.
9. Keep rollback as a simple model-selection change; never replace the default model automatically.

## 7. Acceptance gates / Критерии приёмки

- **G0 — Supply-chain review:** repository ownership/maintainer continuity, pinned source, release integrity, dependency audit, license review and security policy checked.
- **G1 — Hardware preflight:** reproducible environment on the RTX 2060; measured peak VRAM/RAM/disk; no destabilization of the desktop.
- **G2 — Reproducible pilot:** process one explicitly supported small model, preserve original, produce manifest and verify output hashes.
- **G3 — Quality gate:** baseline/candidate comparison for factuality, instruction following, sycophancy, verbosity, refusal correctness and harmful-request handling; no critical regression.
- **G4 — Ollama handoff:** export/quantize/import and verify local inference; model identity and context settings recorded.
- **G5 — Product integration:** Model Lab UI, job status, pause/cancel/recovery, audit and rollback tested; no impact on default installation or core agent runtime.

Until G0–G4 pass, Heretic is a documented candidate only, not an installed or operational Oleg feature.

## 8. License and distribution / Лицензия и распространение

The successor repository declares AGPL-3.0-or-later. Do not copy Heretic source into Oleg, bundle its package into setup.exe, or distribute a combined product until legal review determines the obligations for the intended deployment and distribution model. A separate optional installation does not automatically remove all license obligations. Keep source attribution and license notices if any permitted reuse is later approved.

The base model's license and redistribution terms are separate from Heretic's license and must be checked independently for every model.

## 9. Delivery sequence / Очерёдность

- **Before Windows MVP:** architecture and risk record only; no runtime dependency, no setup.exe payload, no GPU experiment.
- **After Windows MVP:** G0 supply-chain/license review and G1 hardware preflight.
- **Then:** one controlled G2/G3 pilot on a supported small model.
- **Only after passing:** G4 Ollama export/import and a separate proposal for G5 product integration.

## 10. References / Источники

- Original archived project: https://github.com/p-e-w/heretic
- Community successor: https://github.com/Vinay-Umrethe/heretic
- Successor package metadata: https://github.com/Vinay-Umrethe/heretic/blob/master/pyproject.toml
- AGPL-3.0: https://www.gnu.org/licenses/agpl-3.0.html
