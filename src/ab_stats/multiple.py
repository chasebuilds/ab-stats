"""Holm step-down correction for a family of p-values.

Sort the m p-values ascending. The i-th smallest (1-based) gets
    p_adj(i) = max over j <= i of min(1, (m - j + 1) * p(j))
and a hypothesis is rejected when p_adj <= alpha. This controls the
family-wise error rate at alpha under any dependence and is never less
powerful than Bonferroni.
"""

from __future__ import annotations

import math


def holm(pvalues: list[float]) -> list[float]:
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: (math.inf if math.isnan(pvalues[i]) else pvalues[i]))
    adj = [math.nan] * m
    running = 0.0
    for rank, i in enumerate(order):
        p = pvalues[i]
        if math.isnan(p):
            continue
        running = max(running, min(1.0, (m - rank) * p))
        adj[i] = running
    return adj
