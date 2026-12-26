# Манифест релиза Олега 4.2.0-dev6

**Версия:** 4.2.0-dev6
**Ветка:** dev/4.2.0-dev6-bald-hologram
**Платформа:** Windows 11 x64 / Python 3.12
**Дата:** 26 декабря 2026 г.

## Содержимое

- Обновлённый HUD-интерфейс рабочего пространства.
- Процедурная лысая мужская голограмма на главном экране и в голосовом режиме.
- Точечная геометрия макушки, лица, челюсти, ушей и шеи.
- Анимация поворота, мерцания, моргания и движения губ.
- Реакция на громкость микрофона.
- Исправлена асинхронная загрузка initial state через Qt WebChannel callback; ранее интерфейс мог показывать ошибку JSON parse на объекте Promise.
- Сохранён переключатель озвучивания ответов, выключенный по умолчанию.

## Сборка и запуск

- PyInstaller 6.22.3: build completed successfully.
- Portable EXE: 13,547,848 bytes.
- SHA-256: 4adc8a2fbacc0bc47a3a33b755b096b14af41e9121aab488799e98e47ee93eb6.
- Запущен собранный EXE из каталога dist_dev6; окно видимо, Windows сообщает Responding=True.
- Запущенный процесс: PID 4720 на момент проверки.
- Путь: D:/OpenAI/oleg_ui_dev/dist_dev6/Олег/Олег.exe.
- Для корректной работы запускать exe из полной папки Олег, не извлекая его отдельно от _internal.

## Результаты проверки

- Python tests: 172 passed, 2 skipped.
- JavaScript syntax: node --check — success.
- Qt WebEngine/QWebChannel smoke: success.
- Домашняя голограмма: 53,706+ lit canvas pixels.
- Голосовая голограмма: 203,912+ lit canvas pixels.
- QWebChannel transport: available.
- Initial state: loaded, no workspace error toast.
- Mobile 390×844: document scroll width 390 px, sidebar 72 px, no horizontal overflow.

## Артефакты

- Portable: dist_dev6/Олег/Олег.exe и вся папка dist_dev6/Олег.
- Build work: build_dev6.
- Не распространять EXE отдельно от каталога _internal.
- Installer: будет сформирован отдельно при наличии Inno Setup 6.

## Изоляция

Сборка dev6 находится в отдельном Git worktree D:/OpenAI/oleg_ui_dev. Исходная рабочая папка D:/OpenAI/oleg_4_2 и артефакты dev5 не перезаписывались.
