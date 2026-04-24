"""Entry point — `python centipede.py`."""
from __future__ import annotations

import argparse

from wormfield_tui.app import run


def main() -> None:
    p = argparse.ArgumentParser(prog="wormfield-tui")
    p.parse_args()
    run()


if __name__ == "__main__":
    main()
