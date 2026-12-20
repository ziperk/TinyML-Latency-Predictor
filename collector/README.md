# Этап 03 · сбор с ESP32

[Пилот и график](../specs/003-freertos-collector/results.md) · [План](../specs/003-freertos-collector/plan.md) · [Формат](../specs/003-freertos-collector/contracts/serial.md)

## Запуск с установленной прошивкой

Из корня в PowerShell. Нужны Python 3.11, pyserial 3.5, Git и локальная сборка build-003 с тем же ELF, что на устройстве. После проверки [порта](../firmware/docs/board.md) закройте монитор. Подключение вызывает сброс RTS. Оставьте устройство подключённым около 25 секунд.

~~~powershell
firmware/.venv/Scripts/python.exe collector/collect.py --port COM5 --exp load-demo --budget-us 300000
~~~

Параметр бюджета необязателен. 300000 мкс — условное значение. В конце ожидаются два пути и distinct = True. В data/raw/load-demo/<UUID> лежат serial.log и manifest.json. В data/derived/load-demo/<UUID> откройте activity.svg и summary.json. Повтор той же команды получает новый UUID. При отказе проверьте status и reason исходного манифеста. Тайм-аут молчания 10 с, общий предел 180 с. Статус complete означает полную корректную запись. Отдельно проверяйте distinct, иначе программа завершится с ошибкой.

## Воспроизведение без платы

~~~powershell
firmware/.venv/Scripts/python.exe -m unittest discover -s collector
firmware/.venv/Scripts/python.exe collector/report.py data/raw/load-003-pilot/1669d76888a84ac389d235b79cf6be35
~~~

Пересчёт сверяет SHA-256 исходника и сравнивает существующие производные файлы побайтно. При расхождении оставляет их без изменений. Хеши исходников в манифесте относятся к фактическим байтам рабочего дерева в момент опыта, включая окончания строк. Хеши локальных продуктов сборки зависят в том числе от метаданных сборки.

## Сборка с нуля

Подготовьте [окружение](../firmware/docs/environment.md) и [зависимости эталона](../firmware/model/manifest.md). Запустите ESP-IDF PowerShell 5.5.6 в корне. Выполняйте команды по одной, останавливаясь при ненулевом коде.

~~~powershell
Set-Location firmware
$env:IDF_TARGET = 'esp32'
$b = Join-Path $PWD build-003
python "$env:IDF_PATH/tools/idf.py" -B $b -D "SDKCONFIG=$b/sdkconfig" -D "TML_CONTROL=ON" -D "TML_LOAD=ON" reconfigure
ninja -C build-003 -j 6
python -m serial.tools.list_ports -v
python -m esptool --port COM5 -b 460800 verify_flash 0x8000 build-003/partition_table/partition-table.bin
~~~

TML_CONTROL подключает проверенные настройки и артефакты базовой сборки. TML_LOAD заменяет ручной сеанс на TML3. Условия и расписание этапа 03 определяет новый протокол. Для возврата к ручному контролю используйте сохранённый образ build-us4. Запись ниже только для esp32-01 с ранее установленным совместимым загрузчиком, подтверждённым портом, резервной копией и совпавшей таблицей. Будет заменено приложение. NVS со счётчиком остаётся.

~~~powershell
python -m esptool --chip esp32 -p COM5 -b 460800 --before default_reset --after hard_reset write_flash 0x10000 build-003/tinyml_control.bin
Set-Location ..
~~~

После Hash of data verified запустите команду сбора. При wrong firmware сверьте хеши и путь к ELF. Для отдельной проверки отказа выполните следующие команды с подключённой платой. Первая намеренно закрывает дескриптор порта посреди второго вызова, проверяет сохранность префикса и ожидает статус failed. Вторая начинает новую серию со сбросом.

~~~powershell
firmware/.venv/Scripts/python.exe collector/check_disconnect.py --port COM5
firmware/.venv/Scripts/python.exe collector/collect.py --port COM5 --exp load-003-disconnect
~~~
