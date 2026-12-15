# SWCHECK

[English](README.md) · **Русский**

## Язык интерфейса и отчётов

По умолчанию SWCHECK работает на русском. В разделе **Настройки → Язык** выберите **English** или **Русский** и сохраните настройки. Интерфейс обновится без перезапуска. Во время проверки выбор языка недоступен.

GUI и CLI читают общий файл `language.txt` в каталоге данных SWCHECK. Для одной команды укажите `--lang en` или `--lang ru` перед подкомандой. Сохранённая настройка при этом не меняется.

```powershell
.\SWCHECK-CLI.exe --lang ru --help
.\SWCHECK-CLI.exe --lang en object list
.\SWCHECK-CLI.exe --lang ru retry demo-lab
```

Новые отчёты создаются на выбранном языке. История и Retry понимают оба набора листов — «Проблемы», «Все связи», «Устройства», «Вне плана» и `Problems`, `All`, `Devices`, `Unplanned`. Старые объекты и результаты не нужно конвертировать. Формат исходных таблиц, технические названия колонок, коды причин, имена устройств и исходный вывод команд сохраняются.

## Быстрый старт

Для Windows распакуйте **весь** архив GUI из [Releases](https://github.com/manwithwine/swcheck/releases), если он приложен к выпуску. Оставьте `SWCHECK.exe` рядом с папкой `_internal`. Для CLI используйте отдельный архив. Для запуска из исходников см. [GUI](#gui).

Подготовьте SSH-доступ к коммутаторам и проверьте, что они принимают LLDP от соседей. Создайте объект, укажите IP-адреса и загрузите план. Пример первой строки данных в Excel:

| local_host | local_port | remote_host | remote_port |
|---|---|---|---|
| leaf-01 | ce1 | spine-01 | ce29 |

Запустите полную проверку. После исправлений повторите проблемные связи через Retry и завершите работу полной проверкой. Не публикуйте файлы доступа, историю и диагностические логи.

SWCHECK — кроссплатформенный инструмент для проверки фактической физической коммутации сетевых устройств относительно ожидаемой коммутации из `com_table`.

Основной рабочий цикл:

```text
ИК / КЖ -> com_table -> Полная проверка -> Проблемы -> Исправление -> Retry -> Итоговая полная проверка
```

SWCHECK работает локально без внешних сервисов. GitLab и NetBox являются опциональными интеграциями.

## Объекты SWCHECK

Для регулярной работы рекомендуется использовать **Объекты**.

Объект — это локальный workspace конкретного проекта/площадки/этапа, например `DEMO-LAB` или `DEMO-CORE`.

```text
projects/
└── demo-lab/
    ├── workspace.json
    ├── ips.txt
    ├── source/
    │   └── com_table.xlsx
    └── runs/
        ├── run-0001/
        │   ├── com_result.xlsx
        │   ├── run.json
        │   └── debug/          # только при включённой диагностике
        └── run-0002/
            ├── com_result.xlsx
            └── run.json
```

У каждого объекта собственные:

- `com_table`;
- список management IP;
- история запусков;
- retry-chain;
- привязка к GitLab Issue, если GitLab включён.

Учётные данные и настройки интеграций остаются глобальными.

## GUI

Для запуска из исходников установите зависимости в виртуальном окружении Python 3.11 или 3.12.

```bash
python -m pip install -r requirements.txt
python swcheck.py
```

Создайте объект, укажите management IP коммутаторов, добавьте ожидаемую коммутацию
и SSH-доступ. Нажмите «Полная проверка». Excel и история сохраняются в папке объекта.

Слева — список объектов (последний прогон и число проблем) и режим «Без объекта» для разовой
проверки по файлу. Справа три вкладки:

| Вкладка | Что на ней |
|---|---|
| Проверка | карточки «Устройства», «Ожидаемая коммутация», «Доступ»; запуск полной проверки или retry (сразу видно, сколько связей и устройств он затронет); число параллельных сессий, диагностика, публикация в GitLab. Во время прогона — живая таблица устройств: этап, время, ошибка; кнопка «Остановить» |
| Результат | KPI, фильтры по статусам, поиск по хосту/порту/стойке/кабелю, таблица проблем и панель деталей: стойка/юнит/ПП, сигнал по каждой линии, подсказка |
| История | график «проблем на прогон» и список прогонов: открыть в приложении, открыть Excel, retry от выбранного прогона |

«Настройки» (в сайдбаре): тема — «Фирменная светлая» (по умолчанию: оранжевый — главные действия, синий —
навигация и ссылки), «Фирменная тёмная» (те же цвета на графитовом фоне), Solarized светлая или «как в системе»
(фирменная светлая / тёмная); GitLab, NetBox. Значения `aero`/`light` из старого `swcheck_config.json` читаются как
«Фирменная светлая», `dark`/`solarized_dark` — как «Фирменная тёмная».
В интерфейс встроены шрифты IBM Plex (OFL, `assets/fonts`). Для хостов и портов используются
Consolas или DejaVu Sans Mono, если они доступны в системе.

Во время опроса колонка «Вендор» заполняется при выборе драйвера. В результатах карточку
связи можно свернуть. Статус DOWN выделен цветом, а его причина показана отдельно.
Кнопка «Скопировать для монтажника» включает номер кабеля, стойки, юниты,
патч-панели и кроссы, если эти поля заполнены.

### Импорт ИК и КЖ

Кнопка «Создать из ИК / КЖ» преобразует исходные Excel-файлы в `com_table`. Для ИК
используется лист `L1 links`. В КЖ импорт перебирает листы и ищет в первых 30 строках
шапку с колонками `№ кабеля`, `Наименование устройства Source`, `Порт Source`,
`Наименование устройства Dest` и `Порт Dest`. Порядок колонок свободный.
Из подходящих листов переносятся заполненные связи и доступный контекст размещения.
В один импорт можно добавить несколько файлов одного типа.

«Остановить»: новые устройства не берутся, начатые дорабатывают текущую команду, результат не
создаётся, прогон объекта получает статус «Остановлено».

Проверить вид без оборудования — рендер всех экранов на демо-данных (временный каталог,
ваши объекты не затрагиваются):

```bash
python tools/render_screens.py --out screens     # PNG
python tools/render_screens.py --show            # открыть окно с демо-данными
```

Значок (пиксельный клубок, от него по «полу» идёт патч-корд к RJ45) рисуется скриптом
`tools/icon/draw_icon.py`. После правки (нужен Pillow):

```bash
python tools/icon/draw_icon.py    # перезапишет assets/icon.png, icon.ico, icon.svg
```

## Результат Excel

Результирующий workbook содержит:

| Лист | Назначение |
|---|---|
| `Проблемы` | только связи, требующие внимания (открывается первым) |
| `Все связи` | полный результат; фильтр по `status` даёт корректные связи |
| `Устройства` | IP, hostname, вендор и статус каждого устройства: «Опрошено», «Не опрашивалось (retry)» или причина ошибки; `detail` — подробности |
| `Вне плана` | только если есть: LLDP-соседи на портах, которых нет в `com_table`; `planned_for_remote` — где этот сосед должен быть по плану |

Шапка листов светло-голубая, статус `OK` — зелёный, проблемы — красные, «Устройство не опрошено» — серый.
Отдельного листа сводки нет: счётчики (всего / корректно / требуют внимания / по статусам) GUI, история
объекта и GitLab считают по колонке `status` (`classes/result_io.py`). Файлы прошлых версий с листами
`All`/`Problems`/`Devices`/`Summary` читаются как раньше, в том числе для retry.

Колонки результата в конце строки:

- `status` — итог проверки связи понятным текстом. `OK` или одна/несколько проблем через `; `,
  например `Нет LLDP-соседа; Нет сигнала`;
- `hint` — подсказка, где искать проблему.

| status | Что означает |
|---|---|
| OK | LLDP-сосед совпадает с проектом, среди полученных данных о порте и оптике отклонений нет |
| Нет LLDP-соседа | на локальном порту LLDP-сосед не виден |
| Сосед найден на другом порту | на порту соседа нет, а ожидаемый сосед виден на другом порту (куда — в `hint`) |
| Другой хост / Другой порт / Другой хост и порт | LLDP-сосед не совпадает с ожидаемым |
| Порт не в Up | локальный порт не в Up/Connected |
| Сигнал вне нормы | хотя бы одна линия модуля вне −7..+7 dBm |
| Нет сигнала | трансивер сообщил об отсутствии сигнала, например все измеренные линии одного направления ≤ −40 dBm |
| Устройство недоступно / Ошибка авторизации SSH | локальное устройство не опрошено по этой причине |
| Ошибка команды на устройстве / Ошибка разбора вывода / Вендор не поддерживается | устройство не удалось опросить; подробности — `Devices.detail` |
| Устройство не опрошено | локальное устройство не опрашивалось (например, в `local_host` сервер, а `remote_host` тоже не опрошен) |

Если трансивер вернул только пустые показания или маркеры `-` / `N/A`,
в `status_TX` или `status_RX` появляется `No Data`. В GUI такие связи доступны
через фильтр «Нет данных оптики». Само по себе отсутствие измерений не добавляет
строку в «Проблемы» и Retry. Маркер `--` означает отсутствие сигнала, а измеренная
линия вне порога по-прежнему влияет на итог проверки.

Примеры `hint`:

```text
Кабели перепутаны местами: leaf-1:xe14 ↔ leaf-1:xe15
Ожидаемый srv-07:eth1 виден на leaf-1:xe15
Подключённый srv-07:eth1 по плану должен быть на leaf-1:xe14
Сигнал в норме, LLDP нет: проверьте LLDP-агент на srv-stor-02
TX в норме, RX нет: проверьте приёмную жилу/кросс или передатчик на другой стороне
```

**Разворот строк.** Если в строке `com_table` источник — неопрошенный хост (обычно сервер из КЖ),
а назначение — опрошенный коммутатор, связь проверяется со стороны коммутатора и в результате
записывается от него: все пары `local_*`/`remote_*` (хост, порт, стойка, юнит, ПП, кросс)
меняются местами, `label` остаётся.

Оптика: в `current_TX`/`current_RX` выводятся значения всех линий модуля через запятую
(для 40/100G — 4 значения), `status_TX`/`status_RX` считается по худшей линии.

Результаты прошлых версий (с колонками `reason_code`, `reason_comment`) можно подавать на вход,
в том числе для retry: эти колонки отбрасываются при чтении.

### Правила сравнения

- **Hostname** сравнивается без регистра и без DNS-домена: `srv-01.pak.local == SRV-01`.
  Отрезается только хвост, похожий на домен, поэтому `Leaf-1.1-R10U34 != Leaf-1.2-R10U35`.
- **Связи неопрошенного устройства** не помечаются «Нет LLDP-соседа». Если устройство недоступно,
  в строке будет его причина («Устройство недоступно», «Ошибка авторизации SSH», ...), иначе
  «Устройство не опрошено». IP→hostname для недоступных устройств берётся из листа `Устройства`
  предыдущего результата объекта.
- **Ошибки CLI** (`% Invalid input`, `Error: Unrecognized command`) в выводе hostname/LLDP дают
  «Ошибка команды на устройстве»; в выводе сигнала/статуса — предупреждение в листе `Устройства`.
- **Оптика** оценивается по всем линиям модуля: `GOOD`, если все линии в диапазоне
  `SIGNAL_MIN_DBM..SIGNAL_MAX_DBM` (`classes/excel_handler.py`, по умолчанию −7..+7 dBm);
  `No Data`, если измерений нет, `No Signal`, если все измеренные линии ≤ −40 dBm, иначе `BAD`. Отсутствие измерений само по себе не делает исправную связь проблемной.
- **Несколько LLDP-соседей на одном порту** (например, агент прошивки NIC + lldpd):
  совпавший сосед не перетирается другим.

## Debug

GUI: включить `Диагностика: сохранить raw CLI-output` перед запуском.

Direct CLI:

```bash
python main.py com_table.xlsx --debug
```

Object CLI:

```bash
python swcheck_cli.py check demo-lab --debug
```

В object-mode debug хранится внутри конкретного run:

```text
projects/demo-lab/runs/run-0003/debug/
```

## GitLab

GitLab полностью опционален.

При выключенной интеграции все runs продолжают храниться локально.

Рекомендуемая модель:

```text
один GitLab Project: swcheck-results
    |
    +-- Issue #21  [SWCHECK] DEMO-LAB
    |      +-- Run 1
    |      +-- Run 2
    |      `-- Run 3
    |
    +-- Issue #22  [SWCHECK] DEMO-CORE
    `-- Issue #23  [SWCHECK] LAB-AQUARIUS
```

Один GitLab Project используется для множества объектов. Для каждого объекта создаётся/переиспользуется отдельная Issue. Excel и manifest публикуются как immutable Generic Packages.

Если GitLab недоступен, локальный результат не теряется и проверка не считается неуспешной.

## Vendor architecture

Vendor-specific логика находится только в driver-модулях:

```text
classes/vendors/
├── base.py
├── registry.py
├── aquarius.py
├── b4com.py
├── b4tech.py
├── cisco.py
├── huawei.py
└── kornfeld.py
```

Новый CLI-family добавляется отдельным driver-файлом. Registry обнаруживает драйверы автоматически.

| Вендор | Маркер в `show version` | hostname | LLDP | Оптика | Статус портов |
|---|---|---|---|---|---|
| Huawei | `Huawei`/`HUAWEI` | `display sysname` | `display lldp neighbor brief` | `display interface transceiver brief` | `display interface brief` (Protocol; PHY `*down` → `admin down`) |
| Cisco NX-OS | `Cisco` | `show hostname` | `show lldp neighbors` | `show interface transceiver details` (текущие TX/RX в dBm) | `sh int brief \| i Eth` (Status + Reason: `down (Link not connected)`) |
| B4COM | `BCOM` | `show hostname` | `show lldp neighbors detail` | `sh int transceiver detail` (общая таблица TX/RX или отдельные секции мощности) | `sh int brief \| i xe\|ce` |
| B4TECH, Aquarius AQ-N3000 | `B4TECH`, `AQ-N3000` | `show run \| i hostname` | `show lldp neigh br` | `sh transceiver detail` | `show int status` |
| Aquarius (AQ-N6000 и др.) | `Aquarius` | `sh run \| i hostname` (запасной — приглашение CLI) | `show lldp neighbor brief` | `show transceiver status` (все chan) | `show int status \| i eth-` |
| YADRO Kornfeld | `Kornfeld`/`YADRO` | `show running-configuration \| grep hostname` (запасной — приглашение CLI) | `show lldp neighbor` | `show int transceiver dom` (все lane) | `show interface status \| grep Eth\|Mana` (Oper) |

Имена портов в `com_table` должны совпадать с CLI: Aquarius — `eth-0-49`, Kornfeld — `Ethernet53`
(у SONiC 100G-порты нумеруются с шагом 4, поэтому правило `portN == EthernetN` не вводится).

После подключения SWCHECK ждёт CLI-приглашение вида `switch#`, `switch>` или
`<switch>`. Это позволяет выполнять команды после SSH-баннера.

Определение драйвера использует следующие команды:

```text
show version
show ver | i BCOM
dis version | i HUAWEI
```

После определения vendor первым выполняется vendor-specific pre-command:

```text
Huawei   -> screen-length 0 temporary
Остальные -> terminal length 0
```

## Interface matching

Безопасные однозначные соответствия:

```text
port20 == xe20
port20 == ce20
port20 == ge20
port20 == et20
port20 == eth20

GE == eth0
GE == mgmt0
```

SWCHECK намеренно не угадывает многоуровневые имена:

```text
port20 != GigabitEthernet1/0/20
port20 != 100GE1/0/20
```

## CLI: direct / legacy mode

Этот режим удобен для PyCharm, разовых запусков и обратной совместимости.

Полная проверка:

```bash
python main.py com_table.xlsx
```

Retry файла результата:

```bash
python main.py com_result_v3.xlsx --retry-problems
```

Количество параллельных SSH-сессий:

```bash
python main.py com_table.xlsx --workers 4
```

Другой список IP:

```bash
python main.py com_table.xlsx --ips devices.txt
```

Debug:

```bash
python main.py com_table.xlsx --debug
```

Публикация в настроенный GitLab:

```bash
python main.py com_table.xlsx --publish-gitlab --project-name DEMO-LAB
```

Комбинация:

```bash
python main.py com_result_v3.xlsx --retry-problems --workers 4 --ips devices.txt --debug --publish-gitlab --project-name DEMO-LAB
```

## CLI: object mode

Рекомендуется для постоянной эксплуатации.

### Список объектов

```bash
python swcheck_cli.py object list
```

### Создать объект

Пустой:

```bash
python swcheck_cli.py object create DEMO-LAB
```

С готовым `com_table`:

```bash
python swcheck_cli.py object create DEMO-LAB --table ./com_table.xlsx
```

С `com_table` и IP:

```bash
python swcheck_cli.py object create DEMO-LAB --table ./com_table.xlsx --ips ./devices.txt
```

### Показать объект

```bash
python swcheck_cli.py object show demo-lab
```

### Заменить com_table объекта

```bash
python swcheck_cli.py object set-table demo-lab ./new_com_table.xlsx
```

### Заменить список IP

```bash
python swcheck_cli.py object set-ips demo-lab ./devices.txt
```

### Полная проверка объекта

```bash
python swcheck_cli.py check demo-lab
```

С debug:

```bash
python swcheck_cli.py check demo-lab --debug
```

С другим количеством workers:

```bash
python swcheck_cli.py check demo-lab --workers 4
```

С публикацией GitLab:

```bash
python swcheck_cli.py check demo-lab --publish-gitlab
```

Комбинация:

```bash
python swcheck_cli.py check demo-lab --workers 6 --debug --publish-gitlab
```

### Retry

Retry всегда берёт лист `Проблемы` последнего завершённого run объекта и опрашивает только устройства,
которые встречаются в этих строках (IP без известного hostname опрашиваются всегда). Вендор
берётся из листа `Устройства` прошлого результата, этап определения вендора пропускается; если команды
известного драйвера не прошли, вендор определяется заново. Отключение: `--retry-all-devices`,
`--no-vendor-cache` (`main.py`) или `retry <объект> --all-devices`, `--no-vendor-cache` (`swcheck_cli.py`).

```bash
python swcheck_cli.py retry demo-lab
```

С GitLab:

```bash
python swcheck_cli.py retry demo-lab --publish-gitlab
```

### История объекта

```bash
python swcheck_cli.py history demo-lab
```

Пример:

```text
run-0003  completed  retry=True   links=4    ok=4    problems=0
run-0002  completed  retry=True   links=15   ok=11   problems=4
run-0001  completed  retry=False  links=487  ok=472  problems=15
```

### Альтернативный каталог объектов

Полезно для portable/network-share сценария:

```bash
python swcheck_cli.py --projects-dir D:\SWCHECK-PROJECTS object list
```

Linux:

```bash
python swcheck_cli.py --projects-dir /srv/swcheck/projects object list
```

## Windows / Linux

XLSX не требует Microsoft Excel. Чтение/запись выполняют `pandas` и `openpyxl`.

Windows-пользователь может открыть результат Excel/LibreOffice/OnlyOffice. Linux — LibreOffice Calc/OnlyOffice или другим XLSX-compatible приложением.

Сборки PyInstaller создаются отдельно на каждой ОС:

```cmd
build_windows.bat
```

```bash
chmod +x build_linux.sh
./build_linux.sh
```

## Linux: только CLI

GUI на Linux не обязателен: вся проверка, retry, объекты и Excel работают через CLI, PySide6 не нужен.

Из исходников (Python 3.11/3.12):

```bash
cd swcheck
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-cli.txt
export SWCHECK_HOME=~/swcheck-data      # объекты, .env, история
```

Учётные данные — в `$SWCHECK_HOME/.env` (права только владельцу):

```bash
mkdir -p "$SWCHECK_HOME"
cat > "$SWCHECK_HOME/.env" <<'ENV'
DEVICE_USERNAME1=<логин>
DEVICE_PASSWORD1=<пароль>
ENV
chmod 600 "$SWCHECK_HOME/.env"
```

> При запуске из исходников без `SWCHECK_HOME` данные пишутся в каталог проекта (как в PyCharm).

Работа:

```bash
python swcheck_cli.py object create DEMO-LAB --table ./com_table.xlsx --ips ./devices.txt
python swcheck_cli.py check demo-lab --workers 8
python swcheck_cli.py retry demo-lab
python swcheck_cli.py history demo-lab
ls "$SWCHECK_HOME/projects/demo-lab/runs/"     # com_result.xlsx каждого прогона
```

Бинарник без Python на целевой машине:

```bash
./build_linux_cli.sh                  # PYTHON=python3.12 ./build_linux_cli.sh — выбрать интерпретатор
scp -r dist/SWCHECK-CLI user@host:/opt/swcheck/
/opt/swcheck/SWCHECK-CLI/SWCHECK-CLI object list
```

Бинарник PyInstaller работает только на системах с glibc не старее, чем на машине сборки.
Результат `.xlsx` открывается в LibreOffice или забирается по `scp`.

## Тесты

```bash
python -m unittest discover -s tests -v
```

Тестами покрыты vendor detection, pre-command order, B4COM parsing, timestamp cleanup, interface matching, reason codes, diagnostics и workspace lifecycle.

`tests/test_v1_fixes.py` — регрессия на реальном выводе Huawei CE6866 и B4TECH CS2148P
(`tests/fixtures/`, домен обезличен): многолинейная оптика, hostname с точками, ошибки CLI,
перенос Device ID в NX-OS, неопрошенные устройства, кириллические имена объектов.

Перед тестами установите зависимости из `requirements.txt`, включая Netmiko.

## Где SWCHECK хранит локальные данные

При запуске из исходников/PyCharm сохраняется историческое поведение: рабочие файлы находятся в каталоге проекта.

В собранном приложении используется user-writable каталог:

```text
Windows: %LOCALAPPDATA%\SWCHECK
Linux:   $XDG_DATA_HOME/SWCHECK
         или ~/.local/share/SWCHECK
```

Каталог можно явно задать одинаково на Windows/Linux:

```bash
SWCHECK_HOME=/srv/swcheck swcheck
```

Windows PowerShell:

```powershell
$env:SWCHECK_HOME = "D:\SWCHECK-DATA"
.\SWCHECK.exe
```

В `SWCHECK_HOME` хранятся настройки, объекты и локальная история. Это позволяет размещать Linux binary в read-only каталоге и не зависеть от места установки программы.

### CLI binary без Python

При двойном клике по `SWCHECK-CLI.exe` в Проводнике откроется справка с примерами. Нажмите Enter, чтобы закрыть окно. Для запуска проверок откройте PowerShell в распакованной папке CLI и начните с команды `.\SWCHECK-CLI.exe object list`. Команды и вызов справки через `--help` завершаются без ожидания Enter.

Сборочные скрипты создают отдельно GUI и CLI:

```text
Windows:
  dist/SWCHECK/SWCHECK.exe
  dist/SWCHECK-CLI/SWCHECK-CLI.exe

Linux:
  dist/SWCHECK/SWCHECK
  dist/SWCHECK-CLI/SWCHECK-CLI
```

Команды собранного CLI идентичны `python swcheck_cli.py`, например:

```bash
SWCHECK-CLI object list
SWCHECK-CLI check demo-lab --debug
SWCHECK-CLI retry demo-lab --publish-gitlab
SWCHECK-CLI history demo-lab
```
