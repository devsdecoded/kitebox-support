"""Exercise 09, one worked solution. Try starter.py first."""


def expected_rows(ef_search: int, share: float, limit: int) -> float:
    if not 0 <= share <= 1:
        raise ValueError(f"share is a fraction between 0 and 1, got {share}")
    return min(float(limit), ef_search * share)


def filtered_search(ranked: list[str], keep: set[str], limit: int, ef_search: int = 40,
                    iterative: bool = False, max_scan_tuples: int = 20000) -> list[str]:
    looked_at = ranked[:max_scan_tuples] if iterative else ranked[:ef_search]
    return [row for row in looked_at if row in keep][:limit]


def dead_row_line(ef_search: int, limit: int) -> float:
    return max(0.0, 1 - limit / ef_search)


def recall(found: list[str], reference: list[str]) -> float:
    if not reference:
        return 1.0
    return len(set(found) & set(reference)) / len(reference)


def index_names(plan: dict) -> list[str]:
    own = [plan["Index Name"]] if "Index Name" in plan else []
    return own + [name for child in plan.get("Plans", []) for name in index_names(child)]
