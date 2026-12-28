# Video render vertical slice / Ускоренный контур видеорендеринга

## RU

### Цель короткого цикла
Сначала подтверждаем один полный локальный render path на Windows: типизированный storyboard → Remotion TSX → установка зависимостей → подготовка headless browser → H.264/AAC MP4 → техническая проверка → SRT и исходный проект.

### Что объединено
- Подготовка среды и рендер сведены в один вызов: generated Remotion project автоматически устанавливает зависимости через npm и подготавливает browser через Remotion CLI.
- FFmpeg выбирается из системного PATH; если его нет, используется бесплатный локальный бинарник из optional extra `video_render` через imageio-ffmpeg.
- Метаданные MP4 читаются через ffprobe; если отдельный ffprobe не установлен, используется PyAV из того же optional extra.
- Один контрольный сценарий одновременно проверяет генерацию TSX, npm install, browser ensure, Remotion render, FFmpeg mux, наличие аудиопотока и чтение результата.
- Smoke video содержит синхронизированную SRT и тихую аудиодорожку для проверки mux. Это проверка рендер-контура, а не проверка TTS.

### Команда
```powershell
python -m pip install -e ".[dev,video_render]"
python scripts/video_render_smoke.py --output-dir artifacts/video_render_smoke
```

Node.js 22+ должен быть доступен в PATH. Все библиотеки и локальные инструменты бесплатны; npm загружает открытые зависимости, а браузер Remotion загружается локально при первом запуске. Никаких API-ключей или облачных тарифов для этого рендер-среза нет.

### Проверяемые критерии
- Файл MP4 существует и имеет ненулевой размер.
- Разрешение 1280×720, длительность около 5 секунд.
- Видеокодек H.264.
- Есть аудиопоток AAC (в smoke-сценарии — тишина).
- Сформированы SRT и исходники Remotion.
- CI публикует весь проект и отчёт как артефакт.

### Честная граница
Smoke render подтверждает базовую цепочку на GitHub Windows runner. Он не подтверждает ещё реальную работу на пользовательском ПК, работу всех 8 визуальных стилей, генерацию TTS, визуальную проверку отсутствия чёрных кадров, аппаратное ускорение RTX или полноценную 60-минутную сборку. Это отдельные этапы после первого MP4.

## EN

### Short-cycle goal
Prove one complete local Windows render path first: typed storyboard → Remotion TSX → dependency installation → headless browser preparation → H.264/AAC MP4 → technical validation → SRT and editable source project.

### Combined work
- Environment bootstrap is part of the render call: generated projects install npm dependencies and prepare the Remotion browser automatically.
- FFmpeg is resolved from PATH; if absent, the optional `video_render` extra supplies a free local binary through imageio-ffmpeg.
- MP4 metadata is read with ffprobe, with PyAV from the same optional extra as a local fallback.
- One smoke scenario verifies TSX generation, npm install, browser ensure, Remotion render, FFmpeg mux, audio-stream presence and output inspection.
- The smoke video includes SRT and a silent audio track to validate muxing. It is not a TTS acceptance test.

### Command
```powershell
python -m pip install -e ".[dev,video_render]"
python scripts/video_render_smoke.py --output-dir artifacts/video_render_smoke
```

Node.js 22+ must be available on PATH. All libraries and local tools are free; npm downloads open-source dependencies and Remotion downloads its browser locally on first use. This render slice requires no API key or cloud subscription.

### Acceptance
- Non-empty MP4 exists.
- 1280×720 resolution and approximately five-second duration.
- H.264 video codec.
- AAC audio stream exists (silence in the smoke fixture).
- SRT and editable Remotion sources are generated.
- CI uploads the project and render report as an artifact.

### Explicit boundary
The smoke render proves the basic chain on a GitHub Windows runner. It does not yet prove execution on the user's own PC, all eight visual styles, TTS, black-frame visual inspection, RTX acceleration or a full 60-minute render. Those follow after the first real MP4.
