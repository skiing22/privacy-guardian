"""Bugs found by the first real-model run of the CLI (data/samples/patient_note.txt)."""

import re

from app.detectors.types import PiiType, Span
from app.fusion.fuse import fuse
from app.fusion.risk import RiskLevel
from app.graph.build import GraphDeps, build_graph, filter_known, result_of, start_scan
from app.policy.actions import Action
from app.policy.utility import PolicyConfig, decide

T = PiiType


class Fixed:
    def __init__(self, hits: list[tuple[str, PiiType, float]]) -> None:
        self.hits = hits

    def detect(self, text: str) -> list[Span]:
        return [
            Span(m.start(), m.end(), w, t, sc, "ner")
            for w, t, sc in self.hits
            for m in re.finditer(re.escape(w), text)
        ]


def test_pieces_of_a_generalized_value_are_not_leaks() -> None:
    # bug: "30-34" came back as "[REDACTED]-[REDACTED]" after 3 rounds
    t = "age 30-34. DOB 1992."
    spans = [Span(4, 6, "30", T.AGE, 0.9, "ner"), Span(7, 9, "34", T.AGE, 0.9, "ner")]
    assert filter_known(t, spans, ["30-34", "1992"]) == []


def test_generalized_age_survives_the_graph() -> None:
    ner = Fixed([("34", T.AGE, 0.9), ("30", T.AGE, 0.9), ("Arjun Nair", T.PERSON, 0.95)])
    res = result_of(
        start_scan(build_graph(GraphDeps(detectors={"ner": ner})), "Arjun Nair, age 34.", "r1")
    )
    assert res.output == "PERSON_1, age 30-34."
    assert res.rounds == 1


def test_span_never_crosses_a_line_break() -> None:
    # bug: "Kozhikode\nPatient" ate the word Patient and merged two lines
    t = "Sunrise Hospital, Kozhikode\nPatient: Arjun"
    i = t.index("Kozhikode")
    out = fuse(t, [Span(i, i + 17, t[i : i + 17], T.LOCATION, 0.9, "ner")])
    assert [s.text for s in out] == ["Kozhikode"]


def test_business_number_not_overruled_by_risk_loop() -> None:
    # bug: toll-free number was kept as "business number", then masked by the risk loop
    t = "Mr. Nair may call 1800-425-3800 for queries."
    span = Span(18, 31, "1800-425-3800", T.PHONE, 0.95, "rules")
    res = decide(t, [span], lambda _t: 0.0, PolicyConfig())
    assert res.decisions[0].action is Action.KEEP
    assert res.risk.level is RiskLevel.LOW
    assert "1800-425-3800" in res.output


def test_final_risk_covers_whole_document_not_last_round() -> None:
    # bug: after a second round, risk said "clues: none" though "Male" was visible
    ner = Fixed([("Anil", T.PERSON, 0.4)])  # missed in round 1, caught by the verifier
    from app.detectors.context import ContextDetector

    deps = GraphDeps(detectors={"ner": ner, "context": ContextDetector()}, review_threshold=0.0)
    res = result_of(start_scan(build_graph(deps), "Ask Anil, male, today", "r2"))
    assert res.rounds == 2
    assert "gender" in res.risk.clues


def test_leak_check_never_cuts_a_token_in_half() -> None:
    """Live app, 2026-12-30: a round 2 span from the end of one token to the start of the
    next gave "ADDRESS_GOV_ID_6f576f_2818ae"."""
    t = "Sector ADDRESS_3fe0a1 ADDRESS_2818ae, number"
    a, b = t.index("3fe0a1"), t.index("_2818ae")
    cut = Span(a, b, t[a:b], T.GOV_ID, 0.55, "ner")
    assert filter_known(t, [cut], []) == []


def test_leak_next_to_a_token_is_still_caught() -> None:
    t = "Call PERSON_3fe0a1 Mehta today"
    a = t.index("3fe0a1")
    (left,) = filter_known(t, [Span(a, 24, t[a:24], T.PERSON, 0.8, "ner")], [])
    assert (left.start, left.text) == (19, "Mehta")


def test_money_is_not_an_id() -> None:
    """Live app, 2026-12-30: "INR 2,499" became "INR 2,GOV_ID_bbf26c"."""
    for t, piece in (
        ("Amount INR 2,499. Thanks", "499"),
        ("Paid Rs. 1,25,000 today", "25,000"),
        ("Fee ₹2499 only", "2499"),
    ):
        a = t.index(piece)
        assert fuse(t, [Span(a, a + len(piece), piece, T.GOV_ID, 0.59, "ner")], 0.35) == []


def test_money_does_not_hide_a_number_after_it() -> None:
    t = "Paid INR 500 to 9876543210"
    s = Span(16, 26, "9876543210", T.PHONE, 0.9, "ner")
    assert [x.text for x in fuse(t, [s], 0.5)] == ["9876543210"]


def test_helpline_is_not_a_government_id() -> None:
    """Live app, 2026-12-30: "1800 123 4567" was hidden as a government ID."""
    t = "Helpline 1800 123 4567."
    assert fuse(t, [Span(9, 22, "1800 123 4567", T.GOV_ID, 0.71, "ner")], 0.35) == []


def test_helpline_split_by_the_model_stays_visible() -> None:
    """Live app, 2026-12-30: the model found only "425 1234" in "Helpline 1800 425 1234", so
    the cleaned text read "1800 PHONE_…" and the business-number rule (FR-20b) never ran."""
    t = "Helpline 1800 425 1234."
    a = t.index("425")
    assert fuse(t, [Span(a, a + 8, "425 1234", T.PHONE, 0.9, "ner")], 0.35) == [
        Span(9, 22, "1800 425 1234", T.PHONE, 0.9, "ner")
    ]
