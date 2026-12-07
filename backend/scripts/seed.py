"""Load the development geography catalogue.

    uv run python scripts/seed.py

Exits non-zero when anything was rejected, so CI can gate on it.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.logging import configure_logging  # noqa: E402
from app.db.seed.loader import load_seed  # noqa: E402
from app.db.session import dispose_engine, get_session_factory  # noqa: E402


async def main() -> int:
    configure_logging("WARNING")
    factory = get_session_factory()
    async with factory() as session:
        report = await load_seed(session)
    await dispose_engine()
    print(report.render())
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
