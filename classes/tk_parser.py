import pandas as pd
from classes.i18n import tr


# -----------------------------------------------------------------------------
# Output formats
# -----------------------------------------------------------------------------
# ИК сохраняет исторический формат com_table. Эти дополнительные поля нужны
# инженеру ЦОД, чтобы по результату проверки видеть физический путь через ПП.
IK_COM_TABLE_COLUMNS = [
    'local_host',
    'local_rack',
    'local_unit',
    'local_port',
    'local_ppp',
    'local_ppp_cross',
    'remote_ppp_cross',
    'remote_ppp',
    'remote_host',
    'remote_rack',
    'remote_unit',
    'remote_port',
]

# КЖ имеет другой набор дополнительной информации: вместо cross-полей
# в результирующий com_table переносится номер кабеля (label).
KJ_COM_TABLE_COLUMNS = [
    'local_host',
    'local_rack',
    'local_unit',
    'local_port',
    'local_ppp',
    'label',
    'remote_ppp',
    'remote_host',
    'remote_rack',
    'remote_unit',
    'remote_port',
]

# Только эти четыре поля нужны самому движку SWCHECK для проверки линка.
# Все остальные колонки являются контекстом для инженера и могут отличаться
# в зависимости от источника (ИК / КЖ).
REQUIRED_COM_TABLE_COLUMNS = [
    'local_host',
    'local_port',
    'remote_host',
    'remote_port',
]


# -----------------------------------------------------------------------------
# Source mappings
# -----------------------------------------------------------------------------
# Маппинг старой ИК восстановлен из исходного парсера проекта.
# Поля [S] PPP IC 1 и [D] PPP IC 2 в старый com_table не переносились,
# поэтому намеренно здесь отсутствуют.
L1_COLUMN_MAPPING = {
    '[S] Hostname': 'local_host',
    '[S] Rack': 'local_rack',
    '[S] Units': 'local_unit',
    '[S] Port': 'local_port',
    '[S] PPP 1': 'local_ppp',
    '[S] PPP Cross 1': 'local_ppp_cross',
    '[D] PPP Cross 2': 'remote_ppp_cross',
    '[D] PPP 2': 'remote_ppp',
    '[D] Hostname': 'remote_host',
    '[D] Rack': 'remote_rack',
    '[D] Units': 'remote_unit',
    '[D] Port': 'remote_port',
}

CABLE_JOURNAL_COLUMN_MAPPING = {
    '№ кабеля': 'label',
    'Стойка Source': 'local_rack',
    'Позиция(U) Source': 'local_unit',
    'Наименование устройства Source': 'local_host',
    'Порт Source': 'local_port',
    'Патч-панель Source': 'local_ppp',
    'Патч-панель Dest': 'remote_ppp',
    'Стойка Dest': 'remote_rack',
    'Позиция(U) Dest': 'remote_unit',
    'Наименование устройства Dest': 'remote_host',
    'Порт Dest': 'remote_port',
}

VENDOR_KEYWORDS = [
    'b4com', 'b4', 'huawei', 'cisco', 'eltex', 'sw', 'коммутатор', 'сви'
]


def _normalize_header(value):
    """Нормализует заголовок Excel: пробелы, переносы строк и NBSP."""
    if pd.isna(value):
        return ''
    return ' '.join(str(value).replace('\xa0', ' ').split()).strip()


def _find_header_row(xl, sheet_name, required_headers, preview_rows=30):
    """Ищет строку заголовков по наличию обязательных колонок."""
    preview_df = xl.parse(sheet_name, header=None, nrows=preview_rows)
    required = {_normalize_header(h) for h in required_headers}

    for row_index, row in preview_df.iterrows():
        values = {_normalize_header(v) for v in row.tolist() if _normalize_header(v)}
        if required.issubset(values):
            return row_index
    return None


def _prepare_com_table(df, output_columns):
    """
    Подготавливает com_table для конкретного источника.

    output_columns определяет итоговую шапку:
      * IK_COM_TABLE_COLUMNS — для ИК;
      * KJ_COM_TABLE_COLUMNS — для КЖ.

    Строка считается проверяемой только когда заполнены обе стороны линка.
    """
    df = df.copy()

    # Гарантируем наличие всех колонок именно выбранного выходного формата.
    for col in output_columns:
        if col not in df.columns:
            df[col] = None

    # Для LLDP-проверки должны быть известны оба устройства и оба порта.
    df.dropna(subset=REQUIRED_COM_TABLE_COLUMNS, how='any', inplace=True)

    # NaN уже удалены выше, но отдельно убираем пустые/пробельные строки.
    for col in REQUIRED_COM_TABLE_COLUMNS:
        df = df[df[col].astype(str).str.strip().ne('')]

    return df[output_columns]


def _extract_l1_links_from_file(path):
    """Парсит ИК из листа L1 links и возвращает старый формат com_table."""
    xl = pd.ExcelFile(path)

    matched_sheet = next(
        (s for s in xl.sheet_names if _normalize_header(s).lower() == 'l1 links'),
        None,
    )
    if not matched_sheet:
        return []

    header_row_index = _find_header_row(
        xl,
        matched_sheet,
        required_headers=['[S] Hostname', '[S] Port', '[D] Hostname', '[D] Port'],
    )
    if header_row_index is None:
        return []

    df = xl.parse(matched_sheet, header=header_row_index)
    df.columns = [_normalize_header(c) for c in df.columns]

    # Берём только исторически используемые поля ИК + Model для фильтра.
    # [S] PPP IC 1 / [D] PPP IC 2 сознательно не включаем: старый parser
    # их также не переносил в com_table.
    wanted = list(L1_COLUMN_MAPPING.keys()) + ['[S] Model']
    df = df[[col for col in wanted if col in df.columns]].copy()

    # Сохраняем старое поведение: из ИК в com_table попадают только
    # строки, где Source является сетевым устройством поддерживаемого типа.
    if '[S] Model' in df.columns:
        model_series = df['[S] Model'].fillna('').astype(str).str.lower()
        df = df[
            model_series.apply(
                lambda value: any(keyword in value for keyword in VENDOR_KEYWORDS)
            )
        ]
        df.drop(columns='[S] Model', inplace=True, errors='ignore')

    df.rename(columns=L1_COLUMN_MAPPING, inplace=True)

    return _prepare_com_table(
        df,
        IK_COM_TABLE_COLUMNS,
    ).to_dict(orient='records')


def _extract_cable_journal_from_file(path):
    """
    Парсит КЖ независимо от имени листа и положения строки заголовков.

    Из КЖ забираются только поля, необходимые для проверки и последующего
    поиска физической коммутации инженером.
    """
    xl = pd.ExcelFile(path)

    required_headers = [
        '№ кабеля',
        'Наименование устройства Source',
        'Порт Source',
        'Наименование устройства Dest',
        'Порт Dest',
    ]

    all_rows = []

    for sheet_name in xl.sheet_names:
        header_row_index = _find_header_row(
            xl,
            sheet_name,
            required_headers,
        )
        if header_row_index is None:
            continue

        df = xl.parse(sheet_name, header=header_row_index)
        df.columns = [_normalize_header(c) for c in df.columns]

        available_mapping = {
            source: target
            for source, target in CABLE_JOURNAL_COLUMN_MAPPING.items()
            if source in df.columns
        }
        if not available_mapping:
            continue

        df = df[list(available_mapping.keys())].copy()
        df.rename(columns=available_mapping, inplace=True)

        all_rows.extend(
            _prepare_com_table(
                df,
                KJ_COM_TABLE_COLUMNS,
            ).to_dict(orient='records')
        )

    return all_rows


def extract_commutation_data(file_paths):
    """
    Универсальный импорт ИК / КЖ.

    Для каждого выбранного Excel сначала проверяется формат ИК, затем КЖ.
    Несколько файлов одного типа можно объединить в один com_table.

    ИК и КЖ одновременно намеренно не смешиваются, потому что у них разная
    дополнительная шапка. Это позволяет сохранить исторический формат ИК и
    полезное поле label для КЖ без появления искусственных пустых колонок.
    """
    rows_by_type = {
        'ИК': [],
        'КЖ': [],
    }
    detected_types = set()
    errors = []

    for path in file_paths:
        try:
            rows = _extract_l1_links_from_file(path)
            if rows:
                rows_by_type['ИК'].extend(rows)
                detected_types.add('ИК')
                continue

            rows = _extract_cable_journal_from_file(path)
            if rows:
                rows_by_type['КЖ'].extend(rows)
                detected_types.add('КЖ')
                continue

            errors.append(f"{path}: " + tr("формат не распознан"))

        except Exception as exc:
            errors.append(f'{path}: {exc}')

    # Один com_table должен иметь одну понятную физическую модель полей.
    if len(detected_types) > 1:
        errors.append(
            tr('Одновременно выбраны ИК и КЖ. '
               'Создавайте com_table отдельно для каждого типа источника.')
        )
        return [], detected_types, errors

    if 'ИК' in detected_types:
        return rows_by_type['ИК'], detected_types, errors

    if 'КЖ' in detected_types:
        return rows_by_type['КЖ'], detected_types, errors

    return [], detected_types, errors


# Обратная совместимость со старым кодом проекта.
def extract_l1_links_data(file_paths):
    """Старое имя функции оставлено для совместимости существующих вызовов."""
    data, _, _ = extract_commutation_data(file_paths)
    return data
