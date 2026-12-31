"""Reconciliation: every legacy row ends up imported, merged, archived or rejected, and the totals must add up."""

import csv
from collections import Counter, defaultdict
from pathlib import Path

FINAL = ("imported", "merged", "archived", "rejected")


class ReconciliationError(RuntimeError):
    pass


class Report:
    def __init__(self) -> None:
        self.counts: dict[str, Counter[str]] = defaultdict(Counter)
        # (table, legacy_id, outcome, reason): ids and reason codes only, never personal data
        self.rows: list[tuple[str, int | None, str, str]] = []
        self.company_spellings: dict[str, set[str]] = defaultdict(set)

    def source(self, table: str, n: int) -> None:
        self.counts[table]["in"] += n

    def outcome(self, table: str, outcome: str, legacy_id: int | None = None, reason: str | None = None) -> None:
        self.counts[table][outcome] += 1
        if reason:
            self.rows.append((table, legacy_id, outcome, reason))

    def note(self, table: str, legacy_id: int | None, reason: str) -> None:
        """A fix or warning on a row that still counts under its final outcome (e.g. repaired dates)."""
        self.counts[table][f"note:{reason}"] += 1
        self.rows.append((table, legacy_id, "note", reason))

    def check(self) -> None:
        bad = {t: dict(c) for t, c in self.counts.items() if c["in"] != sum(c[o] for o in FINAL)}
        if bad:
            raise ReconciliationError(f"rows not accounted for: {bad}")

    def write(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        lines = [
            "# Legacy import reconciliation",
            "",
            "| table | " + " | ".join(("in", *FINAL)) + " | notes |",
            "|---|" + "---|" * (len(FINAL) + 2),
        ]
        for table, c in sorted(self.counts.items()):
            notes = ", ".join(f"{k[5:]}={v}" for k, v in sorted(c.items()) if k.startswith("note:"))
            lines.append(f"| {table} | " + " | ".join(str(c[k]) for k in ("in", *FINAL)) + f" | {notes} |")
        (directory / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        with (directory / "rows.csv").open("w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([("table", "legacy_id", "outcome", "reason"), *self.rows])
        # utf-8: on Windows the default (cp1252) fails on a company name, after the import has committed
        with (directory / "company_merges.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(("normalized", "spellings"))
            w.writerows((k, " | ".join(sorted(v))) for k, v in sorted(self.company_spellings.items()) if len(v) > 1)
