"""Entry point — `python centipede.py`."""
from __future__ import annotations

import argparse

from centipede_tui.app import run


def main() -> None:
    p = argparse.ArgumentParser(prog="centipede-tui")
    p.parse_args()
    run()


if __name__ == "__main__":
    main()
