import ctypes
import os
import sys

def resource_path(relative_path):
    """ Gibt den absoluten Pfad zurück, egal ob im Skript oder in einer PyInstaller-EXE """
    base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def als_store_paket() -> bool:
    """Läuft die App als Paket aus dem Microsoft Store? Dann hat sie dort schon eine eigene Kennung."""
    if sys.platform != "win32":
        return False
    ohne_paket = 15700  # APPMODEL_ERROR_NO_PACKAGE
    return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(ctypes.c_uint32(0)), None) != ohne_paket
