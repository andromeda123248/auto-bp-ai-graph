# AI games creation 0.2

Стенд запускается командой ./platform/start.ps1 из PowerShell. Локальный адрес http://127.0.0.1:8766/. Для анализа видео нужны Python 3.13, Pillow, imageio-ffmpeg, yt-dlp и авторизованный Codex CLI. AUTO_BP_KNOWLEDGE задаёт каталог базы знаний Markdown.

Код оркестратора фиксируется Git-тегами ai-games-creation-0.1 и ai-games-creation-0.2. Запуск имеет собственный ID и версию workflow, этап имеет ревизию, каждый файл — SHA-256. Номер приложения в Xcode и Google Play относится к самой игре. Архив первого прогона находится в output/releases/AI games creation 0.1. manifest.json сопоставляет файлы с этапами и контрольными суммами. SQLite-снимок сохраняет историю на момент архивации.

Перед выдачей владельцу QA открывает исходник в Blender и импортирует модель в тестовую сцену Unity. Для механики, первого уровня и полной игры требуется проверка запуска. QA фиксирует журнал и изображения до и после жеста. Провал даёт дефект, отсутствие среды блокирует выдачу.

iOS Simulator выполняется на Mac через SSH. На машине оркестратора задайте AUTO_BP_MAC как SSH-псевдоним Mac с работающим входом по ключу. На Mac требуются Xcode с iOS Simulator, та же версия Unity с iOS Build Support и доступный из SSH idb с companion для ввода жестов. Проверка экспортирует отдельный simulator-проект из исходников этой ревизии. Личный iPhone устанавливает device-вариант через Xcode Personal Team.

Android использует Android SDK с adb, build-tools, emulator и настроенным AVD. Настраиваемый внешний исполнитель может быть задан через AUTO_BP_ANDROID_RUNNER или AUTO_BP_IOS_RUNNER. Он получает путь к request.json и оставляет в рабочем каталоге result.json, player.log, before.png и after.png. Встроенный исполнитель используется по умолчанию.
