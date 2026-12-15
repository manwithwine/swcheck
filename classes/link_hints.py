"""Подсказки инженеру и разворот строк com_table.

Модуль работает со списками словарей и не знает про Excel, поэтому
проверяется отдельными тестами.

Термины:
  * plan  — строки com_table (ожидаемая коммутация);
  * entry — LLDP-соседство, собранное с устройства:
            local_host/local_port -> remote_host/remote_port.
"""
from __future__ import annotations

from classes.interface_matcher import InterfaceMatcher, canonical_host

match_port = InterfaceMatcher.match


def _text(value) -> str:
    if value is None:
        return ""
    try:
        if value != value:  # NaN
            return ""
    except Exception:
        pass
    return str(value).strip()


def endpoint(host, port) -> str:
    return f"{_text(host)}:{_text(port)}"


# ---------------------------------------------------------------------------
# Разворот строк
# ---------------------------------------------------------------------------
def swap_pairs(columns) -> list[tuple[str, str]]:
    """Пары колонок local_X/remote_X, которые меняются местами при развороте."""
    names = set(columns)
    return [
        (name, "remote_" + name[len("local_"):])
        for name in columns
        if name.startswith("local_") and "remote_" + name[len("local_"):] in names
    ]


def rows_to_flip(rows, polled_hosts) -> list[int]:
    """Индексы строк, где local_host не опрашивался, а remote_host опрошен.

    Типичный случай: в КЖ источник — сервер, назначение — коммутатор.
    Такую связь можно проверить только со стороны коммутатора.
    """
    result = []
    for index, row in enumerate(rows):
        local = canonical_host(row.get("local_host"))
        remote = canonical_host(row.get("remote_host"))
        if local not in polled_hosts and remote in polled_hosts:
            result.append(index)
    return result


# ---------------------------------------------------------------------------
# Индексы
# ---------------------------------------------------------------------------
class PlanIndex:
    """Где по плану должен быть подключён порт (с любой стороны строки)."""

    def __init__(self, plan_rows):
        self._by_host: dict[str, list[tuple[str, dict, str]]] = {}
        for row in plan_rows:
            for side, other in (("local", "remote"), ("remote", "local")):
                host = canonical_host(row.get(f"{side}_host"))
                if host:
                    self._by_host.setdefault(host, []).append((row.get(f"{side}_port"), row, other))

    def peer_of(self, host, port):
        """(peer_host, peer_port) по плану для host:port, или None."""
        for planned_port, row, other in self._by_host.get(canonical_host(host), ()):
            if match_port(planned_port, port):
                return row.get(f"{other}_host"), row.get(f"{other}_port")
        return None

    def has(self, host, port) -> bool:
        return self.peer_of(host, port) is not None


class NeighborIndex:
    """Где фактически (по LLDP) виден сосед host:port."""

    def __init__(self, entries):
        self._by_remote: dict[str, list[dict]] = {}
        for entry in entries:
            host = canonical_host(entry.get("remote_host"))
            if host:
                self._by_remote.setdefault(host, []).append(entry)

    def seen_at(self, remote_host, remote_port) -> list[dict]:
        return [
            entry for entry in self._by_remote.get(canonical_host(remote_host), ())
            if match_port(remote_port, entry.get("remote_port"))
        ]


# ---------------------------------------------------------------------------
# Подсказки
# ---------------------------------------------------------------------------
def _same_endpoint(host_a, port_a, host_b, port_b) -> bool:
    return canonical_host(host_a) == canonical_host(host_b) and match_port(port_a, port_b)


def neighbor_elsewhere(row, neighbors: NeighborIndex) -> dict | None:
    """Ожидаемый сосед строки виден на другом локальном порту."""
    for entry in neighbors.seen_at(row.get("remote_host"), row.get("remote_port")):
        if not _same_endpoint(entry.get("local_host"), entry.get("local_port"),
                              row.get("local_host"), row.get("local_port")):
            return entry
    return None


def build_hint(row, codes: set[str], neighbors: NeighborIndex, plan: PlanIndex) -> tuple[str, set[str]]:
    """Текст подсказки и (возможно) уточнённый набор reason codes."""
    from classes import reason_codes as RC

    parts = []
    codes = set(codes)
    expected = endpoint(row.get("remote_host"), row.get("remote_port"))
    wrong = {RC.WRONG_REMOTE_HOST, RC.WRONG_REMOTE_PORT, RC.WRONG_REMOTE_HOST_AND_PORT}
    actual_host, actual_port = row.get("current_remote_host"), row.get("current_remote_port")

    found = None
    if codes & ({RC.LLDP_MISSING} | wrong):
        found = neighbor_elsewhere(row, neighbors)

    # Два кабеля поменяны местами: наш сосед стоит на порту X, а сосед с X —
    # у нас. Одна короткая подсказка вместо двух длинных.
    if found and _text(actual_host) and codes & wrong:
        planned = plan.peer_of(actual_host, actual_port)
        if planned and _same_endpoint(planned[0], planned[1], found.get("local_host"), found.get("local_port")):
            here = endpoint(row.get("local_host"), row.get("local_port"))
            there = endpoint(found.get("local_host"), found.get("local_port"))
            return f"Кабели перепутаны местами: {here} ↔ {there}", codes

    if found:
        parts.append(f"Ожидаемый {expected} виден на {endpoint(found.get('local_host'), found.get('local_port'))}")
        if RC.LLDP_MISSING in codes:
            codes.discard(RC.LLDP_MISSING)
            codes.add(RC.NEIGHBOR_ON_OTHER_PORT)

    if _text(actual_host) and codes & wrong:
        planned = plan.peer_of(actual_host, actual_port)
        if planned and not _same_endpoint(planned[0], planned[1], row.get("local_host"), row.get("local_port")):
            parts.append(f"подключённый {endpoint(actual_host, actual_port)} по плану должен быть на {endpoint(*planned)}")

    if RC.LLDP_MISSING in codes and not parts:
        tx, rx = row.get("status_TX"), row.get("status_RX")
        if tx == "GOOD" and rx == "GOOD":
            parts.append(f"Сигнал в норме, LLDP нет: проверьте LLDP-агент на {_text(row.get('remote_host'))}")
        elif tx == "GOOD" and rx == "No Signal":
            parts.append("TX в норме, RX нет: проверьте приёмную жилу/кросс или передатчик на другой стороне")
        elif tx == "No Signal" and rx == "No Signal":
            parts.append("Нет сигнала в обе стороны: кабель не подключён или модуль/порт выключен")

    hint = "; ".join(parts)
    return (hint[:1].upper() + hint[1:]) if hint else "", codes


def unplanned_entries(entries, plan: PlanIndex, polled_hosts=None) -> list[dict]:
    """LLDP-соседства, для которых в com_table нет ни одной строки.

    Порт считается учтённым, если он есть в плане с любой стороны связи.
    """
    result = []
    for entry in entries:
        if plan.has(entry.get("local_host"), entry.get("local_port")):
            continue
        planned = plan.peer_of(entry.get("remote_host"), entry.get("remote_port"))
        result.append({
            "local_host": entry.get("local_host"),
            "local_port": entry.get("local_port"),
            "remote_host": entry.get("remote_host"),
            "remote_port": entry.get("remote_port"),
            "ip_address": entry.get("ip_address"),
            "planned_for_remote": endpoint(*planned) if planned else "",
        })
    return result
