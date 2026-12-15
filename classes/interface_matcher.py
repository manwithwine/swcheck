"""Safe host/interface-name matching shared by all SWCHECK checks.

Все сравнения hostname и имён портов проходят через этот модуль, чтобы
LLDP, сигналы, статусы портов и подсветка Excel использовали одни правила.
"""

import re
import pandas as pd


# Метка домена: начинается с буквы. Последняя метка (TLD) — только буквы.
_DOMAIN_LABEL = re.compile(r"^[a-z][a-z0-9-]*$")


def normalize_text(value):
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    value = str(value).strip().lower()
    return value or None


def canonical_host(value):
    """Hostname без DNS-домена, в нижнем регистре.

    Раньше имя резалось по первой точке, из-за чего ``Leaf-1.1-R10U34`` и
    ``Leaf-1.2-R10U35`` превращались в одинаковый ``leaf-1`` и перепутанные
    кабели между leaf-парой считались OK. Теперь отрезается только хвост,
    похожий на домен: ``srv.pak.local`` -> ``srv``, ``sw1.demo.example.ru`` -> ``sw1``,
    а ``Leaf-1.1-R10U34`` остаётся как есть.
    """
    text = normalize_text(value)
    if not text:
        return None
    parts = text.split(".")
    for index in range(1, len(parts)):
        tail = parts[index:]
        last = tail[-1]
        if (
            len(last) >= 2
            and last.isalpha()
            and all(_DOMAIN_LABEL.match(label) for label in tail)
        ):
            return ".".join(parts[:index])
    return text


def hosts_match(expected, actual):
    left, right = canonical_host(expected), canonical_host(actual)
    return bool(left and right and left == right)


class InterfaceMatcher:
    GENERIC_PHYSICAL_PREFIXES = {"xe", "ce", "ge", "et", "eth"}
    GENERIC_MANAGEMENT_PORTS = {
        "ge": {"eth0", "mgmt0"},
    }
    # Однозначные сокращения Cisco/NX-OS для имён со слэшем (Eth1/1, Te1/0/1).
    # Применяются только к именам вида <буквы><цифры>/..., поэтому не
    # пересекаются с правилом portN == xeN/ethN.
    SLASH_ALIASES = {
        "eth": "ethernet",
        "gi": "gigabitethernet",
        "te": "tengigabitethernet",
        "twe": "twentyfivegige",
        "fo": "fortygigabitethernet",
        "hu": "hundredgige",
    }

    @staticmethod
    def normalize(value):
        text = normalize_text(value)
        return text.replace(" ", "") if text else None

    @classmethod
    def _expand_alias(cls, value):
        match = re.fullmatch(r"([a-z]+)(\d+(?:/\d+)+(?:\.\d+)?)", value)
        if not match:
            return value
        prefix, rest = match.groups()
        return cls.SLASH_ALIASES.get(prefix, prefix) + rest

    @classmethod
    def match(cls, expected, actual):
        expected = cls.normalize(expected)
        actual = cls.normalize(actual)

        if not expected or not actual:
            return False

        if expected == actual:
            return True

        if cls._expand_alias(expected) == cls._expand_alias(actual):
            return True

        management_variants = cls.GENERIC_MANAGEMENT_PORTS.get(expected)
        if management_variants and actual in management_variants:
            return True

        generic = re.fullmatch(r"port(\d+)", expected)
        if not generic:
            return False

        actual_match = re.fullmatch(r"([a-z]+)(\d+)", actual)
        if not actual_match:
            return False

        prefix, number = actual_match.groups()
        return (
            prefix in cls.GENERIC_PHYSICAL_PREFIXES
            and generic.group(1) == number
        )
