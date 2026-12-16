# Первая сборка для esp32-01

15 декабря 2026 года. [Плата и пределы идентификации](board.md) · [Инструменты](environment.md)

Исходная ревизия Git `54cb11f66952f6128081d3bcaf476aeb804ed8f5`, ветка `feat/002-run-esp32-inference`. Рабочее дерево с изменениями, включая новые файлы firmware и правки документов этапа 02. Для точного сравнения исходников ниже приведены хеши. Внешних управляемых компонентов и dependencies.lock у этой минимальной версии нет.

## Сборка

Из корня в терминале ESP-IDF с активным Python 3.11.2. При повторении использовать новую рабочую копию без локального sdkconfig и build. Первую конфигурацию build прервали, затем сборку продолжили той же командой. Отдельная пробная сборка в build-check с другими настройками для записи не используется.

```powershell
Set-Location firmware
$env:IDF_TARGET = 'esp32'
python "$env:IDF_PATH/tools/idf.py" build
python -m esptool --chip esp32 image_info --version 2 build/tinyml_control.bin
python "$env:IDF_PATH/components/partition_table/gen_esp32part.py" build/partition_table/partition-table.bin
```

Проект `tinyml_control`, версия `54cb11f-dirty`, ESP-IDF v5.5.6. По sdkconfig выбраны 160 МГц, управление питанием выключено, тик 100 Гц, UART0 115200 бит/с, flash 4 МБ DIO 40 МГц. Это параметры сборки. В compile_commands.json для app_main.cpp действуют -O2 и последний флаг -std=c++17.

Загрузчик размещается с 0x1000, таблица с 0x8000. Разделы NVS 24 КиБ с 0x9000, phy_init 4 КиБ с 0xf000, factory 1 МиБ с 0x10000. Приложение занимает 130 368 из 1 048 576 байт, остаётся 918 208 байт. Контрольная сумма и проверочный хеш внутри образа прошли проверку image_info. Встроенный build_id совпал с SHA-256 ELF. Хеш файла bin хранится отдельно.

## Файл, размер в байтах и SHA-256

```text
tinyml_control.elf 2597172 05D9497C5F0CBB1B106AE69777F959808CBC874E0CFAF65889BDE4ADC979CD85
tinyml_control.bin 130368 FFB09887E3D2EB5C4D4E4AC65AE243AD72058165D8FACC73716B5A2270D07A8A
partition-table.bin 3072 7F00B6C042A89B15B0CAC534F82ED988CAF29278FF5700B0C511EB1B5BB7C820
bootloader.bin 26000 F224D134D8B570A66F4E4E1CBF5ECFC8FB3D3DD553100EBCD489A5C9C69F015E
sdkconfig 40327 1D6B1063B31B2B99D99ED08214BF2A7015E856C6A7E01DAEA2B002A718602A2B
sdkconfig.defaults 259 7C378B17811976CDAC22183627473DBEB91EEE1E7AAADD34BDE9238AA19368F4
main/app_main.cpp 890 EE264AF57F19A6341752E827D41D892D99F941210F85CF4FF3213E15CD424553
CMakeLists.txt 152 08D6C71657C7CAE817DDCA61E80986258D929C1233C55A3A8E57D72F87FDA036
main/CMakeLists.txt 267 DEA2D3128049A50A738E492C5308EE6178465A441181BC3E91127FDD745E4030
```

## Запись и повторный запуск

Оператор разрешил запись после резервного копирования. Первая копия после перезапуска не прошла сверку. Причина расхождения не установлена. Повторное чтение с сохранением режима загрузчика и проверка до записи дали `verify OK`. Обе копии локальные, исключены из Git. Для восстановления предназначен файл `firmware/private-backups/esp32-01-before-us1-verified.bin` длиной 4 194 304 байта, SHA-256 `447ebabc918d4a623c09b1229f581846013a47fed7751a37bf305d894e18ca26`. Восстановление не выполнялось.

Выполненные команды из firmware для этого экземпляра приведены для аудита. Повторное чтение по тому же пути затрёт исходный файл.

```powershell
python -m esptool --chip esp32 -p COM5 -b 921600 --after no_reset read_flash 0 0x400000 private-backups/esp32-01-before-us1-verified.bin
python -m esptool --chip esp32 -p COM5 -b 460800 --after no_reset verify_flash 0 private-backups/esp32-01-before-us1-verified.bin
Set-Location build
python -m esptool --chip esp32 -p COM5 -b 460800 --before default_reset --after hard_reset write_flash '@flash_args'
```

esptool 4.14.0 подтвердил проверку данных для всех трёх областей. Хеш загрузчика выше относится к файлу до обработки заголовка утилитой. После прошивки дважды выполнили сброс через RTS на COM5 при DTR=false. Для каждого запуска удерживали RTS 150 мс, очищали приёмный буфер перед снятием сброса и читали UART 115200 8N1 в течение двух секунд через pyserial. Сохранены байты без преобразования переводов строк.

[Первый запуск](../../data/raw/boot/esp32-01-us1/boot-1.txt) и [повтор](../../data/raw/boot/esp32-01-us1/boot-2.txt) содержат по одной метке tinyml_control с полным хешем ELF из таблицы, ESP-IDF v5.5.6, revision=3.1, cores=2, reset_reason=1. Загрузчик сообщает 160 000 000 Гц. Оба файла по 2867 байт с одинаковым SHA-256 `17eeb6b872871d29a05da8a6da625bda4111b1f85c6026dfe03c387dcfdb43ae`. После вывода app_main штатно завершается. Это проверка загрузки без модели и измерений.
