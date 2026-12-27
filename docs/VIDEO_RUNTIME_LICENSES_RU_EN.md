# Video runtime licenses and provenance / Лицензии и происхождение видеосреды

## RU

Эта заметка описывает runtime-компоненты, которые provision-скрипт скачивает и которые PyInstaller включает в Windows feature candidate.

| Component | Pinned version | License / provenance | SHA-256 of archive |
|---|---|---|---|
| Node.js | 26.15.1 win-x64 | MIT; official Node.js distribution | d2547f11d5f9b9d227c73ae32ce7c47ea9acfdf1fe77421268909c5e0c37de1e |
| FFmpeg | n9.1-63-g97bfcd7fe3, Windows x64 shared LGPL build | LGPL v3+; FFmpeg-Builds release | c87b9288b5b292f679f3da9ee9a2db9a32fada9166c6f491326b463c5e375494 |
| Canvas | @napi-rs/canvas 1.2.1 | MIT; npm lockfile pins package integrity | package-lock.json |
| Video renderer | blen-labs/explainer-video | Upstream Git submodule pinned in the repository | gitlink commit |

### FFmpeg build choice

- Используется shared LGPL-вариант, а не GPL-сборка с libx264.
- В проверенной сборке присутствует Windows Media Foundation encoder h264_mf; smoke test успешно создал H.264 MP4 через h264_mf.
- VideoEngine выбирает libx264, если он доступен; иначе проверяет h264_mf, h264_nvenc, затем mpeg4.
- FFmpeg запускается как отдельный процесс; приложение не линкует FFmpeg-библиотеки.
- В пакет включаются LICENSE.txt и NOTICE_RU_EN.txt; runtime manifest фиксирует версии и хеши.
- Перед внешним коммерческим распространением необходимо дополнительно проверить полный corresponding-source комплект FFmpeg и всех shared dependencies для выбранного BtbN release, сохранить исходники/ссылки и все обязательные notices. Этот документ не заменяет юридическую проверку.

### Reproducible provisioning

Скрипт scripts/provision_video_bundle.ps1:
1. скачивает официальные Node.js и FFmpeg архивы;
2. проверяет SHA-256 до распаковки;
3. извлекает Node.js 26.15.1 и FFmpeg LGPL shared;
4. устанавливает @napi-rs/canvas по зафиксированному package-lock через npm ci --ignore-scripts;
5. проверяет Node, FFmpeg license/encoder list и Canvas import;
6. записывает VIDEO_RUNTIME_MANIFEST_RU_EN.txt.

По умолчанию runtime устанавливается в %LOCALAPPDATA%\OlegAssistant\tools без прав администратора. Для CI используется -Target Repo, чтобы PyInstaller включил компоненты в _internal.

## EN

This note records the runtime components provisioned by the setup script and included in the Windows feature candidate.

| Component | Pinned version | License / provenance | Archive SHA-256 |
|---|---|---|---|
| Node.js | 26.15.1 win-x64 | MIT; official Node.js distribution | d2547f11d5f9b9d227c73ae32ce7c47ea9acfdf1fe77421268909c5e0c37de1e |
| FFmpeg | n9.1-63-g97bfcd7fe3, Windows x64 shared LGPL build | LGPL v3+; FFmpeg-Builds release | c87b9288b5b292f679f3da9ee9a2db9a32fada9166c6f491326b463c5e375494 |
| Canvas | @napi-rs/canvas 1.2.1 | MIT; npm lockfile pins package integrity | package-lock.json |
| Video renderer | blen-labs/explainer-video | Upstream Git submodule pinned in the repository | gitlink commit |

### FFmpeg build choice

- The shared LGPL variant is used instead of the GPL build with libx264.
- The verified build exposes the Windows Media Foundation h264_mf encoder; a smoke test successfully created an H.264 MP4 through h264_mf.
- VideoEngine prefers libx264 when available; otherwise it probes h264_mf, h264_nvenc, then mpeg4.
- FFmpeg is launched as a separate process; Oleg does not link FFmpeg libraries.
- The package includes LICENSE.txt and NOTICE_RU_EN.txt; the runtime manifest records versions and hashes.
- Before external commercial redistribution, separately verify and preserve the complete corresponding-source package for the selected BtbN FFmpeg release and all shared dependencies, together with all required notices. This document is not a substitute for legal review.

### Reproducible provisioning

scripts/provision_video_bundle.ps1:
1. downloads the official Node.js and FFmpeg archives;
2. verifies SHA-256 before extraction;
3. stages Node.js 26.15.1 and FFmpeg LGPL shared;
4. installs @napi-rs/canvas from the pinned package-lock with npm ci --ignore-scripts;
5. validates Node, FFmpeg license/encoder list and Canvas import;
6. writes VIDEO_RUNTIME_MANIFEST_RU_EN.txt.

By default, the runtime is installed under %LOCALAPPDATA%\OlegAssistant\tools without administrator rights. CI uses -Target Repo so PyInstaller can bundle the components into _internal.
