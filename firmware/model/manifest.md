# Контрольная модель Micro Speech

20 декабря 2026 года. [Исходный файл](https://github.com/tensorflow/tflite-micro/blob/eef8939b0ff9d8ed5638cb33fec118959f7d8fbb/tensorflow/lite/micro/examples/micro_speech/models/micro_speech_quantized.tflite), ревизия `eef8939b0ff9d8ed5638cb33fec118959f7d8fbb`. Файл модели получен без преобразования. Размер 18 800 байт, Git blob `4d10b2ee2378c4f85ce5c58b2bd11ce18b3d09be`. Идентификатор модели SHA-256 `09e5e2a9dfb2d8ed78802bf18ce297bff54281a66ca18e0c23d69ca14f822a83`.

[BUILD примера](https://github.com/tensorflow/tflite-micro/blob/eef8939b0ff9d8ed5638cb33fec118959f7d8fbb/tensorflow/lite/micro/examples/micro_speech/BUILD) включает этот файл в пакет с лицензией корня. [Apache-2.0](LICENSE) допускает использование и распространение с сохранением условий и уведомлений. Текст лицензии сохранён без изменений. Отдельный корневой NOTICE в этой ревизии по пути NOTICE не найден. Записи речи не распространяются.

Схема TFLite 3, идентификатор TFL3. Операции RESHAPE → DEPTHWISE_CONV_2D → FULLY_CONNECTED → SOFTMAX. Вход int8 [1,1960], масштаб 0.10171568393707275, нулевая точка −128. Выход int8 [1,4], масштаб 1/256, нулевая точка −128. Порядок классов по [описанию примера](https://github.com/tensorflow/tflite-micro/tree/eef8939b0ff9d8ed5638cb33fec118959f7d8fbb/tensorflow/lite/micro/examples/micro_speech) — тишина, неизвестное слово, yes, no.

Для проверки вычислений используется синтетический вход. Элемент с индексом i от нуля равен (37i mod 256) − 128. Один байт на элемент в порядке индексов, без заголовка и повторного квантования. Это проверка конкретного тензора, качество распознавания речи не оценивается.

## Артефакты проверки

| Файл | SHA-256 |
|---|---|
| input.bin | `b1b7d8cd25bf7c3f803225ba9bd049e4038472b97b533bd70ea7745d6c2b741e` |
| reference.json | `9bf296ebf6333c55c97c0b26ec0f748a493489736fc437dc96f1fb2829e289f8` |

LiteRT 2.5.0, BUILTIN_REF, один поток. Эталон `[-128,-109,-77,58]`. [Проверка на плате](../docs/model-check.md).

## Получение эталона

Из корня проекта в PowerShell с Python 3.11.2 выполнить

```powershell
uv venv firmware/.venv --python 3.11.2
uv pip install --link-mode copy --python firmware/.venv/Scripts/python.exe -r firmware/tests/requirements.txt
firmware/.venv/Scripts/python.exe firmware/tests/reference.py
firmware/.venv/Scripts/python.exe -m unittest discover -s firmware/tests
```

Скрипт по умолчанию повторно вычисляет и сверяет [эталон](reference.json). Для первоначального создания в пустом каталоге артефактов рядом с весами использован флаг `--generate`. Изменение эталона требует новой версии. Для одинаковых целочисленных операций принято покомпонентное равенство с допуском 0. Идентификатор эталона — SHA-256 точных байтов reference.json.
