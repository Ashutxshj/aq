from datetime import datetime

from app.store import DATA_DIR, parse_datetime


def now() -> datetime:
    """Return the fixed instant declared by the seed data; never consult OS time."""
    import json

    with (DATA_DIR / "meta.json").open(encoding="utf-8") as handle:
        return parse_datetime(json.load(handle)["now"])
