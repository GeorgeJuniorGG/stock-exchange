"""Per-symbol serialization using PostgreSQL transaction-level advisory locks.

Matching for a given symbol must be serialized so that price-time priority and
quantity accounting stay correct under concurrent submissions. A transaction
advisory lock keyed by the symbol does this at the database level, so it holds
even if several app instances run at once. The lock releases automatically when
the transaction commits or rolls back.
"""

from __future__ import annotations

import hashlib

from sqlalchemy import text
from sqlalchemy.orm import Session

# Postgres advisory locks take a signed 64-bit key. Hash the symbol into range.
_INT64_MIN = -(2**63)
_INT64_MAX = 2**63 - 1


def _symbol_key(symbol: str) -> int:
    digest = hashlib.sha256(symbol.encode("utf-8")).digest()[:8]
    value = int.from_bytes(digest, "big", signed=False)
    # Fold into the signed 64-bit range Postgres expects.
    return (value % (_INT64_MAX - _INT64_MIN + 1)) + _INT64_MIN


def lock_symbol(session: Session, symbol: str) -> None:
    """Acquire the transaction advisory lock for `symbol`.

    Blocks until the lock is available; released at transaction end.
    """
    session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _symbol_key(symbol)})
