"""Print scenarios with their gold and wrong states (no LLM, no network):
    python -m tastealign.datagen.preview --family S3 --n 3 --seed 1
"""
from __future__ import annotations

import argparse
import random

from tastealign.datagen import corrupt
from tastealign.datagen.events import BUILDERS, build
from tastealign.datagen.state import compute_state
from tastealign.datagen.applying import format_applying


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", default="S1", choices=sorted(BUILDERS))
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    for i in range(a.n):
        sc = build(a.family, a.seed, i)
        g = compute_state(sc.events, sc.for_whom, sc.query_time, sc.season)
        print(f"\n=== {sc.family} #{i}  for={sc.for_whom}  time={sc.query_time}  persona: {sc.persona['style']}")
        for e in sc.events:
            print(f"  t{e.t} {e.kind:<16} {e.owner:<14} {e.scope:<9} {e.pref.model_dump(exclude_defaults=True)} {e.request or ''} {e.note}")
        print(f"  ask: {sc.request}")
        print(f"  GOLD  : {format_applying(g)}   must_not={g.must_not_apply} relaxed={g.relaxed} conflict={g.conflict}")
        for c in corrupt.make_k(sc, g, random.Random(a.seed * 1000 + i)):
            print(f"  WRONG : [{c.error_type}] {format_applying(c.state)}")


if __name__ == "__main__":
    main()
