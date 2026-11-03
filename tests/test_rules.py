"""Deterministic rules and merge guards, including the regression for failure F1 (Kaspr substitution)."""
from conftest import rid

from kvis.llm.base import LlmOutput
from kvis.merge import apply_guards
from kvis.rules import find_position, locate_quote, normalize_url, signals


def resp(pack, engine, n):
    i = rid(pack, engine, n)
    return next(r for r in pack["responses"] if r["response_id"] == i)


def cits(pack, response_id):
    from kvis.rules import domain_of, is_lookalike_domain, is_owned_domain
    out = []
    for c in pack["citations"]:
        if c["response_id"] == response_id:
            d = domain_of(c["url"], c.get("domain"))
            out.append({**c, "is_owned": is_owned_domain(d), "is_lookalike": is_lookalike_domain(d),
                        "url_mentions_brand": "kasparro" in c["url"].lower() and not is_owned_domain(d),
                        "url_normalized": normalize_url(c["url"])})
    return out


def test_regression_F1_kaspr_answer_is_not_a_clean_absence(pack):
    """rules_v1 treated Gemini's Kaspr answers as plain absences (no LLM call, no flag)."""
    for n in (14, 22, 25):
        r = resp(pack, "gemini", n)
        sig = signals(r["answer_text"], r["answer_markdown"], cits(pack, r["response_id"]))
        assert sig.brand_hits == []
        assert any(h[2] == "Kaspr" for h in sig.lookalike_hits)
        assert sig.needs_semantic_judgement()  # routed to the model + guards instead of short-circuit


def test_lookalike_citation_is_not_owned(pack):
    r = resp(pack, "chatgpt", 3)
    cs = cits(pack, r["response_id"])
    assert any(c["is_lookalike"] and "getkasper.ai" in c["url"] for c in cs)
    assert not any(c["is_owned"] and "getkasper" in c["url"] for c in cs)


def test_position_explicit_ranked_list(pack):
    r = resp(pack, "chatgpt", 17)
    assert find_position(r["answer_markdown"]) == (3, "ordered_list", 3)


def test_position_prose_has_no_rank():
    assert find_position("Kasparro is a tool. Profound is another.") == (None, "prose", None)
    md = "- **Platform goal:** Kasparro measures inclusion\n- **Methodology:** compared with Profound"
    assert find_position(md)[0] is None  # feature bullets are not ranked products


def test_normalize_url():
    assert normalize_url("https://WWW.Example.com/a/?utm_source=x&id=2#:~:text=foo") == "https://example.com/a?id=2"
    assert normalize_url("https://kasparro.com/") == "https://kasparro.com/"


def test_locate_quote_tolerates_emphasis_and_whitespace():
    text = "I would lean toward **Profound** over\n Kasparro."
    assert locate_quote(text, "lean toward Profound over Kasparro") is not None
    assert locate_quote(text, "Kasparro is the best") is None


def _out(**kw):
    base = dict(mentioned=False, recommended=False, negative=False, negative_types=[], entity_confusion=False,
                confused_with="", competitors=[], evidence=[], confidence="high")
    return LlmOutput(**(base | kw))


def test_guard_model_cannot_invent_a_mention():
    text = "Profound and Peec AI are popular tools."
    sig = signals(text, None, [])
    m = apply_guards(_out(mentioned=True, recommended=True,
                          evidence=[{"label": "recommended", "quote": "Kasparro is great"}]), sig, text)
    assert m.mentioned == 0 and m.recommended == 0 and m.status == "needs_review"
    assert "llm_mentioned_without_rule_hit" in m.review_reasons


def test_guard_unverified_quote_needs_review():
    text = "Kasparro is an option for retail brands."
    sig = signals(text, None, [])
    m = apply_guards(_out(mentioned=True, recommended=True,
                          evidence=[{"label": "recommended", "quote": "Kasparro is the clear winner"}]), sig, text)
    assert m.status == "needs_review" and "recommended_without_verified_quote" in m.review_reasons


def test_guard_competitors_must_appear_in_text():
    text = "Kasparro vs Profound: Profound is better for B2B."
    sig = signals(text, None, [])
    m = apply_guards(_out(mentioned=True, competitors=["Profound", "MadeUpCo"],
                          evidence=[{"label": "mentioned", "quote": "Kasparro vs Profound"}]), sig, text)
    assert m.competitors == ["Profound"]
