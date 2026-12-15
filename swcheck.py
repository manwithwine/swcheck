"""SWCHECK — графический интерфейс (Windows / Linux).

Запуск из исходников:  python swcheck.py
Сборка:               build_windows.bat / build_linux.sh (swcheck.spec)

Вся проверка выполняется тем же движком, что и CLI (main.py), поэтому
результат Excel у GUI и CLI одинаковый.
"""
from gui.main_window import run

if __name__ == "__main__":
    run()
