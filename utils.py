import sys
import os

def resource_path(relative_path):
    """ Gibt den absoluten Pfad zurück, egal ob im Skript oder in einer PyInstaller-EXE """
    base_path = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)