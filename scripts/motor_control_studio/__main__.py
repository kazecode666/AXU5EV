"""Launch Studio, or prepare an XSDB script locally without opening a target."""

import argparse
from pathlib import Path

from .prepare import Candidate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", choices=("SELFTEST", "REAL"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--e4-config", type=Path, help="reviewed E4 bench-v1 package only")
    args = parser.parse_args()
    if args.prepare:
        if not args.output:
            parser.error("--prepare requires --output")
        try:
            candidate = Candidate.load(args.prepare)
            candidate.save_xsdb(args.output)
        except (OSError, ValueError, KeyError, IndexError) as error:
            parser.exit(1, f"{error}\n")
        print(f"Vitis workspace: {candidate.workspace}\nLaunch: {candidate.launch}\n"
              f"XSDB script: {args.output.resolve()}\nHardware execution: NOT_RUN")
        return 0
    if args.output:
        parser.error("--output is used with --prepare")

    if args.e4_config:
        from . import parameters
        profile = parameters.load_config(args.e4_config)
        values = profile["values"]
        if (not values.get("e4") or values.get("protection_source") != "bench-v1"
                or values.get("trip_ready") is not True or not values.get("protection_record", "").startswith("reviewed:")):
            parser.error("E4 requires a matching reviewed bench-v1 package")
        parameters.E4_CONFIG = profile

    from PySide6.QtWidgets import QApplication
    from .style import configure_scale, style
    from .window import Studio, studio_settings

    configure_scale(studio_settings())
    app = QApplication([])
    style(app)
    window = Studio()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
