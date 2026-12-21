# us4-c20-v1 · контроль остановлен

20.12.2026 UTC+05. Первая версия, родителя нет. По [протоколу](../../../firmware/docs/control.md) требуются три полные серии. После двух S попытки остановлены без замены. [№41](../../raw/c20-v1/esp32-01-41/run.md) полная, n = 1600, медиана 252252, p95 252846, IQR 594, максимум 252854 мкс. Квантили по рангам ceil(p × n), IQR = Q75 − Q25. [№42](../../raw/c20-v1/esp32-01-42/run.md) не прошла проверку целостности. Последняя запись 4334, контрольных вызовов 1587. Отсутствуют end и Costs. Нельзя установить, завершила ли вычисления сама плата.

Брак 1/2 = 50%. Потери 22/(2 × 4356) = 0,253%. Размахи между тремя перезагрузками не определены. Обе попытки исключены из [нового самостоятельного контроля](../us4-c21-v2/summary.md). Пилоты в расчёт не входят.

## Воспроизведение

Оператор Codex. Схема TML1 v1, расчёт US4 v2, Python 3.11.2. [Инструкция](../../../specs/002-run-esp32-inference/quickstart.md), [машинный результат](summary.json), [SHA-256 всех исходников эксперимента](manifest.md). Два запуска summary.py дали одинаковые байты и код возврата. 27 тестов unittest прошли. Хеши Python приведены после нормализации CRLF в LF.

| Файл | SHA-256 |
| --- | --- |
| manifest.md | `6e07e677b31fdb6c6e853ed311e6863584e244c60e49face0be9837a11e01822` |
| summary.json | `4958ac76e1e5922529df5e318bbbfa583de189ea56c11bd0d4cc45c1af323254` |
| [summary.py](../../../firmware/tests/summary.py) | `93fc2e96075a2893e72cf0411335f445b2f28c7257e1fee695d89c4f585b14ef` |
| [control.py](../../../firmware/tests/control.py) | `34bdc224decbd3b4b80a13035c7120b8e9e6cee481919a94e32ccdd2804a46a5` |
| [check_log.py](../../../firmware/tests/check_log.py) | `fbfcba92a48d0252ad4b0aa5b434a7f7e6312e8356b0350ad7ad4709d599253d` |
| [config_id.py](../../../firmware/tests/config_id.py) | `bda5806d9c9f41677439f2a142d3d95ffb29daa38de7ccd3232715b429a1a80a` |
| [pilot.py](../../../firmware/tests/pilot.py) | `5df6dcd983b37686375459724ed932114d81b06be94a9c94709e1dbcfa087507` |
| [plots.py](../../../firmware/tests/plots.py) | `c9df25a8698cb5c7f3569b462baea7b43060c4494bbaab9a0067fc1966b69b7d` |
