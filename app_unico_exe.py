"""Ponto de entrada do executável do app único (PyInstaller). Em desenvolvimento use `python -m app_unico`."""
import sys

from app_unico.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
