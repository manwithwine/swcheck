"""Excel input/output and result classification for SWCHECK."""

from pathlib import Path
import os

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Border, Side, PatternFill, Font, Alignment
from openpyxl.utils import get_column_letter

from classes.interface_matcher import InterfaceMatcher, canonical_host
from classes import link_hints
from classes.i18n import get_language, tr
from classes.report_translations import display_report_text
from classes import result_io
from classes import reason_codes as RC


# Порог оптики задаётся в одном месте. -40 dBm и ниже по всем линиям = света нет.
SIGNAL_MIN_DBM = -7.0
SIGNAL_MAX_DBM = 7.0
NO_SIGNAL_DBM = -40.0
NO_SIGNAL_MARKERS = {"", "-", "--", "n/a", "na", "-inf", "inf"}

STATUS_OK = "OK"
STATUS_MISMATCH = "Ошибка"
STATUS_NO_LINK = "Линк отсутствует"
STATUS_NOT_POLLED = "Не опрошено"


RESULT_COLUMNS = [
    "current_remote_host",
    "current_remote_port",
    "status",
    "current_TX",
    "current_RX",
    "status_TX",
    "status_RX",
    "port_status",
    "hint",
]

# Внутренняя колонка расчёта: в Excel не пишется, превращается в текст status.
REASON_COLUMN = "reason_code"
# Колонки прошлых версий результата: удаляются при чтении, чтобы retry по
# старому файлу не тащил их дальше.
LEGACY_RESULT_COLUMNS = ["reason_code", "reason_comment", "swapped"]
# Текст статуса устройства в листе Devices.
DEVICE_STATUS_CHECKED = "Опрошено"
DEVICE_STATUS_NOT_POLLED = "Не опрашивалось (retry)"
UNPLANNED_COLUMNS = ["local_host", "local_port", "remote_host", "remote_port", "ip_address", "planned_for_remote"]


class ExcelHandler:
    def __init__(self, template_file, retry_only=False, output_dir=None, output_name=None):
        self.template_file = str(template_file)
        self.retry_only = retry_only
        self.output_dir = str(output_dir) if output_dir else None
        self.output_name = output_name

    @staticmethod
    def normalize_hostname_for_matching(hostname):
        # Имя сохранено для совместимости; правила — в interface_matcher.
        return canonical_host(hostname)

    @staticmethod
    def normalize_interface_name(interface):
        return InterfaceMatcher.normalize(interface)

    @staticmethod
    def interfaces_match(expected_interface, actual_interface):
        return InterfaceMatcher.match(expected_interface, actual_interface)

    def _available_sheets(self):
        try:
            with pd.ExcelFile(self.template_file) as workbook:
                return workbook.sheet_names
        except Exception:
            return []

    def load_source_dataframe(self):
        """Load a plain com_table or a previous SWCHECK result.

        Normal run from a result uses the All sheet.
        Retry mode uses Problems, so already-correct links are not queried again.
        """
        sheets = self._available_sheets()
        problems_sheet = result_io.find_sheet(sheets, "problems")
        all_sheet = result_io.find_sheet(sheets, "all")
        if self.retry_only and problems_sheet:
            df = pd.read_excel(self.template_file, sheet_name=problems_sheet)
        elif all_sheet:
            df = pd.read_excel(self.template_file, sheet_name=all_sheet)
        else:
            df = pd.read_excel(self.template_file)

        # Previous result columns are transient; every run calculates them again.
        df = df.drop(columns=[c for c in RESULT_COLUMNS + LEGACY_RESULT_COLUMNS if c in df.columns], errors="ignore")
        return df

    def load_plan_dataframe(self, source_df):
        """Полный план для подсказок и листа Unplanned.

        В retry source_df — только Problems; без All правильные связи
        выглядели бы как «лишние».
        """
        all_sheet = result_io.find_sheet(self._available_sheets(), "all")
        if self.retry_only and all_sheet:
            return pd.read_excel(self.template_file, sheet_name=all_sheet)
        return source_df

    @staticmethod
    def _orient_rows(df, polled_hosts):
        """Разворачивает строки 'сервер -> коммутатор', если опрошен только коммутатор.

        В результате такая строка записана со стороны коммутатора: local_* и
        remote_* (хост, порт, стойка, юнит, ПП, кросс) поменяны местами.
        """
        indexes = link_hints.rows_to_flip(df.to_dict("records"), polled_hosts)
        if not indexes:
            return 0
        labels = df.index[indexes]
        for left, right in link_hints.swap_pairs(list(df.columns)):
            left_values = df.loc[labels, left].copy()
            df.loc[labels, left] = df.loc[labels, right].values
            df.loc[labels, right] = left_values.values
        return len(indexes)

    def _add_hints(self, df, lldp_entries, plan_df):
        neighbors = link_hints.NeighborIndex(lldp_entries)
        plan = link_hints.PlanIndex(plan_df.to_dict("records"))
        hints, codes_out = [], []
        for row in df.to_dict("records"):
            codes = {c for c in str(row.get("reason_code") or "").split(";") if c and c != RC.OK}
            hint, codes = link_hints.build_hint(row, codes, neighbors, plan)
            hints.append(hint)
            codes_out.append(RC.join_codes(codes))
        df["hint"] = hints
        df[REASON_COLUMN] = codes_out
        return plan

    def duplicate_file(self, version=1):
        template_dir = Path(self.output_dir).resolve() if self.output_dir else Path(self.template_file).resolve().parent
        template_dir.mkdir(parents=True, exist_ok=True)
        if self.output_name:
            candidate = template_dir / self.output_name
            if candidate.exists():
                candidate.unlink()
            return str(candidate)
        candidate = template_dir / f"com_result_v{version}.xlsx"
        if candidate.exists():
            return self.duplicate_file(version + 1)
        return str(candidate)

    @staticmethod
    def add_new_headers(df):
        for column in RESULT_COLUMNS:
            df[column] = None
        return df

    @staticmethod
    def _signal_values(val):
        """'-0.82, -0.63, -1.05' -> [-0.82, -0.63, -1.05]; маркеры 'нет данных' пропускаются."""
        if val is None or (not isinstance(val, str) and pd.isna(val)):
            return []
        numbers = []
        for token in str(val).split(","):
            token = token.strip().lstrip("+").lower()
            if token == "--":
                numbers.append(NO_SIGNAL_DBM)
                continue
            if token in NO_SIGNAL_MARKERS:
                continue
            try:
                numbers.append(float(token))
            except ValueError:
                continue
        return numbers

    @classmethod
    def _get_signal_status(cls, val):
        """Статус по ВСЕМ линиям модуля (раньше — только по первой).

        No Data: измерений нет. No Signal: все измеренные линии <= -40 dBm.
        BAD: хотя бы одна линия вне [SIGNAL_MIN_DBM; SIGNAL_MAX_DBM].
        """
        numbers = cls._signal_values(val)
        if not numbers:
            return "No Data"
        if all(n <= NO_SIGNAL_DBM for n in numbers):
            return "No Signal"
        if all(SIGNAL_MIN_DBM <= n <= SIGNAL_MAX_DBM for n in numbers):
            return "GOOD"
        return "BAD"

    @staticmethod
    def _port_status_bad(value):
        if value is None or pd.isna(value) or not str(value).strip():
            return False
        value = str(value).strip().lower()
        good = {"up", "connected", "connect", "linkup", "link-up"}
        return value not in good

    @classmethod
    def _problem_mask(cls, df):
        return df[REASON_COLUMN].fillna(RC.OK).ne(RC.OK)

    def _assign_reason_codes(self, df, device_results=None):
        device_results = device_results or []
        host_device_errors = {}
        polled_hosts = set()
        for result in device_results:
            host = canonical_host(result.get("local_host"))
            code = result.get("reason_code")
            if host and result.get("status") == "checked":
                polled_hosts.add(host)
            if host and code and code != RC.OK:
                host_device_errors.setdefault(host, set()).add(code)
        # Только при реальном прогоне (есть статусы устройств) можно утверждать,
        # что local_host не опрашивался. Иначе — старая логика.
        track_polling = any(result.get("status") for result in device_results)

        reason_codes, statuses = [], []
        for row in df.to_dict("records"):
            local_host = canonical_host(row.get("local_host"))
            status = row.get("status")

            if track_polling and local_host not in polled_hosts:
                # Не опрошенное устройство не может дать LLDP: писать LLDP_MISSING
                # здесь — значит отправить инженера искать несуществующую проблему.
                codes = set(host_device_errors.get(local_host, set())) or {RC.LOCAL_DEVICE_NOT_POLLED}
                reason_codes.append(RC.join_codes(codes))
                statuses.append(STATUS_NOT_POLLED)
                continue

            codes = set()
            actual_host = row.get("current_remote_host")
            actual_port = row.get("current_remote_port")
            if pd.isna(actual_host) and pd.isna(actual_port):
                codes.add(RC.LLDP_MISSING)
            else:
                host_ok = self.hosts_match(row.get("remote_host"), actual_host)
                port_ok = self.interfaces_match(row.get("remote_port"), actual_port)
                if not host_ok and not port_ok:
                    codes.add(RC.WRONG_REMOTE_HOST_AND_PORT)
                elif not host_ok:
                    codes.add(RC.WRONG_REMOTE_HOST)
                elif not port_ok:
                    codes.add(RC.WRONG_REMOTE_PORT)

            if self._port_status_bad(row.get("port_status")):
                codes.add(RC.LOCAL_INTERFACE_DOWN)

            signal_states = {str(row.get("status_TX") or ""), str(row.get("status_RX") or "")}
            if "BAD" in signal_states:
                codes.add(RC.SIGNAL_CRITICAL)
            if "WARNING" in signal_states:
                codes.add(RC.SIGNAL_WARNING)
            if "No Signal" in signal_states:
                codes.add(RC.SIGNAL_UNAVAILABLE)

            codes.update(host_device_errors.get(local_host, set()))
            reason_codes.append(RC.join_codes(codes))
            statuses.append(status)

        df[REASON_COLUMN] = reason_codes
        df["status"] = statuses
        return df

    @staticmethod
    def hosts_match(expected, actual):
        left, right = canonical_host(expected), canonical_host(actual)
        return bool(left and right and left == right)

    @staticmethod
    def _rows_by_host(df):
        """canonical local_host -> индексы строк. Убирает O(N*M) перебор iterrows."""
        index = {}
        for idx, host in df["local_host"].items():
            key = canonical_host(host)
            if key:
                index.setdefault(key, []).append(idx)
        return index

    def _find_row(self, df, index, local_host, local_port):
        for idx in index.get(canonical_host(local_host), ()):
            if self.interfaces_match(df.at[idx, "local_port"], local_port):
                return idx
        return None

    def _populate_lldp(self, df, new_data, index=None):
        index = index if index is not None else self._rows_by_host(df)
        for item in new_data:
            if isinstance(item, tuple):
                local_host, local_port, remote_host, remote_port = item
            elif isinstance(item, dict):
                local_host = item.get("local_host")
                local_port = item.get("local_port")
                remote_host = item.get("remote_host")
                remote_port = item.get("remote_port")
            else:
                continue

            idx = self._find_row(df, index, local_host, local_port)
            if idx is None:
                continue
            # На одном порту бывает несколько LLDP-соседей (например, LLDP-агент
            # прошивки NIC + lldpd ОС). Совпавший сосед не перетирается чужим.
            if df.at[idx, "status"] == STATUS_OK:
                continue
            host_ok = self.hosts_match(df.at[idx, "remote_host"], remote_host)
            port_ok = self.interfaces_match(df.at[idx, "remote_port"], remote_port)
            df.at[idx, "current_remote_host"] = remote_host
            df.at[idx, "current_remote_port"] = remote_port
            df.at[idx, "status"] = STATUS_OK if host_ok and port_ok else STATUS_MISMATCH

    def _populate_signal(self, df, signal_data, index=None):
        index = index if index is not None else self._rows_by_host(df)
        for signal in signal_data:
            idx = self._find_row(df, index, signal.get("local_host"), signal.get("local_port"))
            if idx is None:
                continue
            tx, rx = signal.get("TX"), signal.get("RX")
            df.at[idx, "current_TX"] = tx
            df.at[idx, "current_RX"] = rx
            df.at[idx, "status_TX"] = self._get_signal_status(tx)
            df.at[idx, "status_RX"] = self._get_signal_status(rx)

    def _populate_status(self, df, interface_status_data, host_by_ip, index=None):
        index = index if index is not None else self._rows_by_host(df)
        for ip, entries in (interface_status_data or {}).items():
            hostname = host_by_ip.get(ip)
            if not hostname:
                continue
            for status_info in entries:
                idx = self._find_row(df, index, hostname, status_info.get("interface"))
                if idx is not None:
                    df.at[idx, "port_status"] = status_info.get("status")

    def populate_and_compare(self, new_data, signal_data, interface_status_data=None, device_results=None):
        result_file = self.duplicate_file()
        source_df = self.load_source_dataframe()
        plan_df = self.load_plan_dataframe(source_df)
        df = self.add_new_headers(source_df).reset_index(drop=True)
        df[RESULT_COLUMNS] = df[RESULT_COLUMNS].astype(object)

        polled_hosts = {
            canonical_host(r.get("local_host")) for r in (device_results or [])
            if r.get("status") == "checked" and r.get("local_host")
        }
        if polled_hosts:
            flipped = self._orient_rows(df, polled_hosts)
            if flipped:
                print(f"{tr('Развёрнуто строк (проверка со стороны коммутатора)')}: {flipped}")
        index = self._rows_by_host(df)

        self._populate_lldp(df, new_data, index)
        self._populate_signal(df, signal_data, index)

        host_by_ip = {}
        for result in device_results or []:
            if result.get("ip") and result.get("local_host"):
                host_by_ip[result["ip"]] = result["local_host"]
        for item in list(new_data) + list(signal_data):
            if isinstance(item, dict) and item.get("ip_address") and item.get("local_host"):
                host_by_ip.setdefault(item["ip_address"], item["local_host"])
        self._populate_status(df, interface_status_data, host_by_ip, index)

        missing = df["current_remote_host"].isna() & df["current_remote_port"].isna()
        df.loc[missing, "status"] = STATUS_NO_LINK
        self._assign_reason_codes(df, device_results=device_results)
        lldp_entries = [item for item in new_data if isinstance(item, dict)]
        plan = self._add_hints(df, lldp_entries, plan_df)
        unplanned = pd.DataFrame(link_hints.unplanned_entries(lldp_entries, plan), columns=UNPLANNED_COLUMNS)

        problems_mask = self._problem_mask(df)
        reason_codes = df[REASON_COLUMN].fillna(RC.OK)

        # В Excel — только понятный текст статуса, без внутренних кодов.
        df["status"] = reason_codes.apply(RC.status_text)
        df = df.drop(columns=[REASON_COLUMN])
        problems = df[problems_mask].copy()

        device_rows = []
        for result in (device_results or []):
            state = result.get("status")
            if state == "checked":
                text = DEVICE_STATUS_CHECKED
            elif state == "not_polled":
                text = DEVICE_STATUS_NOT_POLLED
            else:
                text = RC.status_text(result.get("reason_code") or RC.COMMAND_FAILED)
            device_rows.append({
                "ip_address": result.get("ip"),
                "hostname": result.get("local_host"),
                "vendor": result.get("vendor"),
                "status": text,
                "detail": result.get("error", ""),
            })
        devices = pd.DataFrame(device_rows, columns=["ip_address", "hostname", "vendor", "status", "detail"])

        # Листы: Проблемы (первым), Все связи, Устройства, Вне плана — только если есть.
        # Сводка не пишется отдельным листом: её считает result_io.summarize()
        # по колонке status (GUI, история, GitLab).
        with pd.ExcelWriter(result_file, engine="openpyxl") as writer:
            problems.to_excel(writer, index=False, sheet_name=result_io.PROBLEMS)
            df.to_excel(writer, index=False, sheet_name=result_io.ALL)
            devices.to_excel(writer, index=False, sheet_name=result_io.DEVICES)
            if len(unplanned):
                unplanned.to_excel(writer, index=False, sheet_name=result_io.UNPLANNED)

        self._format_workbook(result_file)
        return result_file

    def _format_workbook(self, file_path):
        wb = load_workbook(file_path)
        thin = Side(style="thin", color="BDD7EE")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)
        header_fill = PatternFill("solid", fgColor="DDEBF7")   # светло-голубая шапка
        header_font = Font(color="1F3B57", bold=True)
        red_fill = PatternFill("solid", fgColor="F8D7DA")
        green_fill = PatternFill("solid", fgColor="E2EFDA")
        amber_fill = PatternFill("solid", fgColor="FFF2CC")
        grey_fill = PatternFill("solid", fgColor="EDEDED")

        for ws in wb.worksheets:
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            ws.sheet_view.showGridLines = False

            for cell in ws[1]:
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(vertical="center")
            ws.row_dimensions[1].height = 24

            for row in ws.iter_rows():
                for cell in row:
                    cell.border = border
                    cell.alignment = Alignment(vertical="top")

            for col_cells in ws.columns:
                values = [str(c.value) if c.value is not None else "" for c in col_cells[:200]]
                width = min(max(max((len(v) for v in values), default=0) + 2, 11), 38)
                if col_cells[0].value in ("hint", "status", "detail"):
                    width = 60 if col_cells[0].value == "hint" else 34
                    for cell in col_cells[1:]:
                        cell.alignment = Alignment(vertical="top", wrap_text=True)
                ws.column_dimensions[get_column_letter(col_cells[0].column)].width = width

            if ws.title in {result_io.ALL, result_io.PROBLEMS}:
                headers = {c.value: c.column for c in ws[1]}
                status_col = headers.get("status")
                tx_col = headers.get("status_TX")
                rx_col = headers.get("status_RX")
                port_col = headers.get("port_status")
                not_polled = RC.STATUS_LABELS[RC.LOCAL_DEVICE_NOT_POLLED]

                for row in range(2, ws.max_row + 1):
                    if status_col:
                        value = ws.cell(row, status_col).value
                        ws.cell(row, status_col).fill = (
                            green_fill if value == RC.STATUS_LABELS[RC.OK]
                            else grey_fill if value == not_polled
                            else red_fill
                        )
                    for col in (tx_col, rx_col):
                        if col:
                            cell = ws.cell(row, col)
                            if cell.value in {"BAD", "No Signal"}:
                                cell.fill = red_fill
                            elif cell.value == "No Data":
                                cell.fill = amber_fill
                    if port_col and self._port_status_bad(ws.cell(row, port_col).value):
                        ws.cell(row, port_col).fill = red_fill

                # Highlight expected vs actual LLDP mismatch using the same matcher.
                rh, rp = headers.get("remote_host"), headers.get("remote_port")
                ch, cp = headers.get("current_remote_host"), headers.get("current_remote_port")
                if all((rh, rp, ch, cp)):
                    for row in range(2, ws.max_row + 1):
                        expected_h, actual_h = ws.cell(row, rh).value, ws.cell(row, ch).value
                        expected_p, actual_p = ws.cell(row, rp).value, ws.cell(row, cp).value
                        if actual_h and not self.hosts_match(expected_h, actual_h):
                            ws.cell(row, rh).fill = amber_fill
                            ws.cell(row, ch).fill = red_fill
                        if actual_p and not self.interfaces_match(expected_p, actual_p):
                            ws.cell(row, rp).fill = amber_fill
                            ws.cell(row, cp).fill = red_fill

            if ws.title == result_io.DEVICES:
                headers = {c.value: c.column for c in ws[1]}
                status_col = headers.get("status")
                if status_col:
                    for row in range(2, ws.max_row + 1):
                        value = ws.cell(row, status_col).value
                        ws.cell(row, status_col).fill = (
                            green_fill if value in (DEVICE_STATUS_CHECKED, DEVICE_STATUS_NOT_POLLED) else red_fill
                        )

        # Put the actionable sheet first when opening the workbook.
        if result_io.PROBLEMS in wb.sheetnames:
            wb.active = wb.sheetnames.index(result_io.PROBLEMS)
        # Translate after formatting so classification and coloring are invariant.
        if get_language() == "en":
            for ws in wb.worksheets:
                for header in ws[1]:
                    if header.value not in ("status", "hint", "detail"):
                        continue
                    for row in range(2, ws.max_row + 1):
                        cell = ws.cell(row, header.column)
                        if isinstance(cell.value, str):
                            cell.value = tr(cell.value) if header.value == "detail" else display_report_text(cell.value)
                ws.title = display_report_text(ws.title)
        wb.save(file_path)
