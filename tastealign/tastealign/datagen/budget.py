"""Budget guard: stops a run BY ITSELF before it can burn the team's only credits (Pavin's)."""
from __future__ import annotations

import threading


class BudgetStop(RuntimeError):
    """Raised when the cost cap is crossed or the teacher keeps returning unusable replies."""


class Budget:
    def __init__(self, cfg: dict, warmup: int = 50):
        self.max_cost = float(cfg["max_cost_usd"])
        self.max_invalid = float(cfg["abort_if_invalid_rate"])
        self.p_in, self.p_out = float(cfg["price_in_per_m"]), float(cfg["price_out_per_m"])
        self.warmup = warmup
        self.cost, self.calls, self.invalid = 0.0, 0, 0
        self._lock = threading.Lock()

    def add(self, usage, valid: bool, cached: bool = False) -> None:
        """Call after every teacher reply. `usage` has prompt_tokens / completion_tokens (cached replies: zeros).
        A cached reply is not new evidence about the prompts (RC-10: the retried failed ids replayed their old bad replies and tripped the guard at $0.00),
        so it is not counted in the invalid-rate window."""
        if cached:
            return
        with self._lock:
            self.cost += usage.prompt_tokens / 1e6 * self.p_in + usage.completion_tokens / 1e6 * self.p_out
            self.calls += 1
            self.invalid += (not valid)
            if self.cost > self.max_cost:
                raise BudgetStop(f"cost ${self.cost:.2f} > max_cost_usd ${self.max_cost}")
            if self.calls == self.warmup and self.invalid / self.calls > self.max_invalid:
                raise BudgetStop(f"{self.invalid}/{self.calls} invalid replies in the first {self.warmup}: "
                                 f"check the prompts before spending more")

    def summary(self) -> str:
        return f"calls={self.calls} invalid={self.invalid} cost=${self.cost:.2f}"
