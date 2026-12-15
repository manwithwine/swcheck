from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


_TRANSLIT = str.maketrans({
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
    "я": "ya",
})


def slugify(value: str, default: str = "swcheck-project") -> str:
    """Имя каталога объекта. Кириллица транслитерируется.

    Раньше 'Скала' и 'Аквариус' оба давали пустой slug -> одинаковый каталог,
    и второй объект не создавался ("уже существует").
    """
    value = str(value or "").strip().lower().translate(_TRANSLIT)
    value = re.sub(r"[^a-z0-9._-]+", "-", value).strip("-._")
    return value or default


@dataclass(frozen=True)
class ProjectContext:
    name: str
    key: str
    source_path: str

    @classmethod
    def from_input(cls, input_path: str, explicit_name: str | None = None):
        path = Path(input_path).expanduser().resolve()
        name = (explicit_name or path.parent.name or path.stem).strip()
        return cls(name=name, key=slugify(name), source_path=str(path))
