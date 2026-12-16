# Среда минимальной прошивки

Проверка 15 декабря 2026 года в Windows PowerShell. Команды доступны из окружения ESP-IDF. Для повторения в VS Code открыть терминал ESP-IDF, затем выполнить команды таблицы.

| Команда | Получено |
| --- | --- |
| `$env:IDF_PATH` | `C:\Espressif\frameworks\esp-idf-v5.5.6` |
| `python "$env:IDF_PATH\tools\idf.py" --version` | ESP-IDF v5.5.6 |
| `python --version` | 3.11.2 |
| `cmake --version` | 3.30.2 |
| `ninja --version` | 1.12.1 |
| `xtensa-esp32-elf-gcc --version` | GCC 14.2.0, esp-14.2.0_20260121 |
| `python -m pip check` | No broken requirements found. |

Пути по `Get-Command python, cmake, ninja, xtensa-esp32-elf-gcc` относительно `C:\Espressif\`

- `python_env\idf5.5_py3.11_env\Scripts\python.exe`
- `tools\cmake\3.30.2\bin\cmake.exe`
- `tools\ninja\1.12.1\ninja.exe`
- `tools\xtensa-esp-elf\esp-14.2.0_20260121\xtensa-esp-elf\bin\xtensa-esp32-elf-gcc.exe`

Версии совпадают с [планом](../../specs/002-run-esp32-inference/plan.md). Вызов через Python исключает путаницу с версией обёртки idf.py.exe. Проверка зависимостей Python не подтверждает сборку или подключение платы.
