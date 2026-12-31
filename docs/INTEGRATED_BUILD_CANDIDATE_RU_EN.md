# Integrated Build Candidate Manifest — RU/EN

## RU

### Назначение

`tools/build_candidate_manifest.py` проверяет манифест интегрированной сборки Олега. Манифест фиксирует точные версии Core, микросервисов и контрактов, результаты обязательных проверок, контрольные суммы артефактов и точку отката.

Валидный манифест **не означает**, что сборка принята. Статус `candidate` означает, что запись структурно корректна и файлы совпадают с SHA-256. Статус `accepted` допускается только при успешном прохождении всех обязательных gates и наличии сведений о подтверждении.

### Обязательные поля

- `schema_version`: сейчас только `1`.
- `candidate_version`, `created_at`.
- `core`: repository, ref, полный 40-символьный commit SHA.
- `services[]`: name, version, repository, ref, commit SHA, contract_version.
- `contracts[]`: name, version, commit SHA.
- `checks`: unit_tests, contract_tests, integration_tests, security_checks, lifecycle_recovery, packaged_smoke, end_to_end.
- `artifacts[]`: name, относительный path и SHA-256.
- `rollback`: previous_candidate и backup_ref.
- `acceptance`: candidate / accepted / rejected. Для accepted обязательны approved_by и approved_at.

### Запуск

Из корня репозитория:

```powershell
python tools/build_candidate_manifest.py path\to\candidate-manifest.json
python tools/build_candidate_manifest.py path\to\candidate-manifest.json --require-accepted
```

Код завершения: `0` — манифест корректен; `1` — ошибка структуры, файла или SHA-256; `2` — манифест корректен, но не имеет статуса accepted при использовании `--require-accepted`.

Проверка не запускает тесты и не удостоверяет истинность приложенных CI-ссылок. Evidence fields — ссылки/идентификаторы для независимой проверки. Нельзя отмечать gate как passed до получения реального результата. Не добавляйте секреты и персональные токены в манифест.

## EN

### Purpose

`tools/build_candidate_manifest.py` validates an Oleg Integrated Build Candidate manifest. It pins exact Core, microservice and contract revisions, required gate results, artifact checksums and rollback references.

A valid manifest **does not mean** that a build is accepted. `candidate` means the record is structurally valid and artifact files match their SHA-256 values. `accepted` is permitted only when every required gate passed and explicit approval metadata is present.

### Required fields

- `schema_version`: currently `1` only.
- `candidate_version`, `created_at`.
- `core`: repository, ref and full 40-character commit SHA.
- `services[]`: name, version, repository, ref, commit SHA and contract_version.
- `contracts[]`: name, version and commit SHA.
- `checks`: unit_tests, contract_tests, integration_tests, security_checks, lifecycle_recovery, packaged_smoke and end_to_end.
- `artifacts[]`: name, relative path and SHA-256.
- `rollback`: previous_candidate and backup_ref.
- `acceptance`: candidate / accepted / rejected. accepted requires approved_by and approved_at.

### Usage

Run from the repository root:

```powershell
python tools/build_candidate_manifest.py path\to\candidate-manifest.json
python tools/build_candidate_manifest.py path\to\candidate-manifest.json --require-accepted
```

Exit codes: `0` valid manifest; `1` invalid structure, file or SHA-256; `2` valid manifest that is not explicitly accepted when `--require-accepted` is used.

The validator does not execute tests or attest that attached CI evidence is genuine. Evidence fields are references for independent review. Never mark a gate passed before a real result exists. Do not put secrets or personal tokens in the manifest.


## Unified Build-Oleg integration / Интеграция в Build-Oleg

### RU
- `Build-Oleg.ps1` автоматически формирует `candidate-manifest.json` рядом с `build-manifest.json` после сборки и проверяет его встроенным Python helper.
- Candidate manifest формируется из точного source branch/commit, включённых компонентов реестра, исполняемых файлов, bundled executables и runtime assets с SHA-256.
- Пока Windows acceptance gates не запускались, их статус остаётся `not_run`. Успешный pytest отражается только в `unit_tests`; остальные gates не повышаются автоматически.
- `acceptance.status` всегда остаётся `candidate`. Скрипт не выдаёт сборку за accepted release.
- После `Deploy` rollback section обновляется фактическим путём предыдущей версии или честным значением `none`, если ранее установленной версии не было.
- `Verify` проверяет и build manifest, и candidate manifest, включая все SHA-256.

### EN
- `Build-Oleg.ps1` automatically creates `candidate-manifest.json` beside `build-manifest.json` after the build and validates it with the bundled Python helper.
- The candidate manifest pins the exact source branch/commit, enabled registry components, executables, bundled executables and runtime assets with SHA-256.
- Until Windows acceptance gates actually run, their status remains `not_run`. A successful pytest run is recorded only under `unit_tests`; other gates are never promoted automatically.
- `acceptance.status` remains `candidate`. The builder never labels an unaccepted build as an accepted release.
- After `Deploy`, the rollback section is updated with the real previous-version backup path, or `none` when there was no previous installation.
- `Verify` validates both the build manifest and candidate manifest, including all SHA-256 values.
