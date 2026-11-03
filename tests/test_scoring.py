"""Deterministic score arithmetic, checked against hand-computed values."""
import pytest

from kvis.scoring import components, metrics, response_score, wilson


def row(status="ok", m=0, r=0, n=0, x=0, c=0, **kw):
    return {"status": status, "mentioned": m, "recommended": r, "negative": n, "entity_confusion": x,
            "owned_citation_count": c, "kasparro_position": kw.get("pos")}


@pytest.mark.parametrize("r, expected", [
    (row(), 0.0),                                  # absent
    (row(m=1), 0.55),                              # 0.40 + 0.15 (mention, not negative)
    (row(m=1, n=1), 0.40),                         # negative removes the clean-mention credit
    (row(m=1, r=1), 0.90),                         # 0.40 + 0.35 + 0.15
    (row(m=1, r=1, c=2), 1.00),                    # + 0.10 owned citation
    (row(m=1, r=1, n=1, c=1), 0.85),               # recommended but criticised
    (row(m=1, r=1, c=1, x=1), 0.0),                # entity confusion overrides everything
])
def test_response_score(r, expected):
    assert response_score(components(r)) == pytest.approx(expected)


def test_failed_rows_excluded_not_zeroed():
    rows = [row(m=1), row(m=1, r=1), row(status="failed", m=None), row(status="skipped")]
    m = metrics(rows, min_coverage=0.5)
    assert m["valid"] == 2 and m["failed"] == 1 and m["skipped"] == 1 and m["eligible"] == 4
    assert m["coverage"] == 0.5
    assert m["visibility_index"]["point"] == pytest.approx(100 * (0.55 + 0.90) / 2)
    assert m["rates"]["inclusion"]["k"] == 2 and m["rates"]["inclusion"]["n"] == 2


def test_low_coverage_gives_null_index():
    rows = [row(m=1), row(status="failed"), row(status="failed")]
    m = metrics(rows, min_coverage=0.8)
    assert m["visibility_index"]["point"] is None and m["visibility_index"]["reason"] == "insufficient_coverage"


def test_needs_review_bounds():
    rows = [row(m=1, r=1), row(), row(status="needs_review", m=1)]
    m = metrics(rows, min_coverage=0.5)
    assert m["visibility_index"]["point"] == pytest.approx(45.0)        # (0.9 + 0) / 2
    assert m["visibility_index"]["low"] == pytest.approx(30.0)          # (0.9 + 0 + 0) / 3
    assert m["visibility_index"]["high"] == pytest.approx(100 * 1.9 / 3, abs=0.01)  # index rounded to 2 dp


def test_wilson_interval():
    assert wilson(0, 0) is None
    lo, hi = wilson(0, 75)
    assert lo == 0.0 and hi == pytest.approx(0.0487, abs=1e-3)
    lo, hi = wilson(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-3) and hi == pytest.approx(0.7634, abs=1e-3)


def test_position_stats():
    m = metrics([row(m=1, pos=3), row(m=1, pos=1), row(m=1)], min_coverage=0.5)
    assert m["position"]["listed_k"] == 2 and m["position"]["mean_position"] == 2.0
