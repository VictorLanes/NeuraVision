"""Ponto de entrada do NeuraVision VMS (usado também pelo PyInstaller)."""
import sys

from neuravision.main import main

if __name__ == "__main__":
    sys.exit(main())
