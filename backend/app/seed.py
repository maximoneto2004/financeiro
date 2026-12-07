"""Seed command: each enabled module creates its defaults and, on a new database, demo data.

Usage:
    python -m app.seed              # defaults; demo data only on a brand-new database
    python -m app.seed --no-demo    # defaults only
    python -m app.seed --demo       # add demo data now
    python -m app.seed --clear-demo # remove demo data (it will not come back by itself)
"""

import argparse

from app.config import get_settings
from app.db import SessionLocal
from app.modules import SeedOptions, enabled_modules


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed the database")
    parser.add_argument("--no-demo", action="store_true", help="skip fictitious demo data")
    parser.add_argument("--demo", action="store_true", help="add demo data now")
    parser.add_argument("--clear-demo", action="store_true", help="remove fictitious demo data")
    args = parser.parse_args()
    options = SeedOptions(demo=args.demo, no_demo=args.no_demo, clear_demo=args.clear_demo)

    with SessionLocal.begin() as session:
        for module in enabled_modules(get_settings()):
            if module.seed:
                for line in module.seed(session, options):
                    print(line)


if __name__ == "__main__":
    main()
