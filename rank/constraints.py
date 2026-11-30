"""Hard-constraint stage (system C, stage 3).

Products are never deleted: a stable partition puts candidates that pass every
constraint first, then those that could not be verified (no CAD price, no size list),
then those that fail. Order inside each group is kept (i.e. the re-ranker's order).
Prices are compared in CAD (``pipeline.fx``), since Catalog offers come in mixed currencies.
"""

from __future__ import annotations

from pipeline.common import check, intent_in_cad

_GROUP = {"pass": 0, "unverifiable": 1, "fail": 2}


def constraint_partition(cands: list[dict], intent: dict) -> tuple[list[int], list[str]]:
    """Return (new order as indices into ``cands``, status per original candidate)."""
    ic = intent_in_cad(intent)
    status = [check(c, ic) for c in cands]
    order = sorted(range(len(cands)), key=lambda i: (_GROUP[status[i]], i))
    return order, status
