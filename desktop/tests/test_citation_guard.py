"""Tests for core/citation_guard.py. The IDs used here are ones the 8B model
actually produced on the Pushdo evaluation set."""
import pytest

from core import citation_guard as cg


def test_corpus_loads_and_is_not_empty():
    ids = cg.framework_ids()
    assert len(ids) > 300
    assert "A.8.7" in ids


def test_iso_2022_renumbering_is_caught():
    """A.16 is 2013 numbering. The 2022 Annex A runs A.5.1 to A.8.34."""
    assert cg.normalise("A.16.2") not in cg.framework_ids()
    result = cg.audit("Mapped to ISO 27001 A.16.2 (Information security incident management).")
    assert result["unknown"] == ["A.16.2"]
    assert result["known"] == []


def test_real_control_is_accepted():
    result = cg.audit("Mapped to ISO 27001 A.8.7 (Protection against malware).")
    assert result["known"] == ["A.8.7"]
    assert result["unknown"] == []


def test_existing_but_unretrieved_id_is_ungrounded_not_unknown():
    """TA0009 is real but was not retrieved. Weaker signal than invented."""
    result = cg.audit("See MITRE ATT&CK TA0009.", context="[ISO_27001 A.8.7] malware")
    assert result["unknown"] == []
    assert result["ungrounded"] == ["TA0009"]


def test_case_reference_is_not_read_as_a_control():
    """A case number, not control IR-2017. The pattern caps digits at three."""
    assert cg.extract_control_ids("Case reference IR-2017-0627-JP") == []


@pytest.mark.parametrize("text,expected", [
    ("CWE-79 cross-site scripting", ["CWE-79"]),
    ("technique T1566.001", ["T1566.001"]),
    ("category A01:2025", ["A01:2025"]),
    ("function PR.PS", ["PR.PS"]),
    ("control AC-2", ["AC-2"]),
    ("GDPR Art.32", ["Art.32"]),
    ("PCI Req3", ["Req3"]),
    ("SOC 2 CC6.1", ["CC6.1"]),
    ("HIPAA 164.308(a)(1)", ["164.308(a)(1)"]),
])
def test_every_framework_family_is_recognised(text, expected):
    assert cg.extract_control_ids(text) == expected


def test_precision_is_none_when_nothing_was_cited():
    """No citations is not bad citations, so it must not score 0."""
    assert cg.audit("The host was rebuilt.")["precision"] is None


def test_annotate_adds_a_warning_naming_the_bad_id():
    out = cg.annotate("Mapped to A.8.7 and A.16.2.")
    assert cg.WARNING_MARKER in out
    assert "A.16.2" in out.split(cg.WARNING_MARKER)[1]
    assert out.startswith("Mapped to A.8.7 and A.16.2.")


def test_annotate_leaves_a_clean_answer_untouched():
    clean = "Mapped to ISO 27001 A.8.7 (Protection against malware)."
    assert cg.annotate(clean) == clean


def test_annotate_does_not_delete_the_reference():
    """Removing the ID would break the sentence it sits in."""
    out = cg.annotate("Incident handling maps to A.16.2.")
    assert "A.16.2" in out.split(cg.WARNING_MARKER)[0]
