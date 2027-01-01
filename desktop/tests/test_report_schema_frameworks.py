"""The report schema and the loaded corpus have to list the same frameworks.

They did not. The app loaded twelve and the schema accepted three, so a finding
citing PCI DSS or ISO 27001 failed validation and took the whole report with it.
"""
import typing

import pytest

from core.frameworks import FRAMEWORK_NAMES
from core.reports.schema import Finding, FrameworkName


def _allowed():
    return set(typing.get_args(FrameworkName))


def test_schema_allows_every_loaded_framework():
    missing = set(FRAMEWORK_NAMES) - _allowed()
    assert not missing, f"loaded but rejected by the report schema: {sorted(missing)}"


def test_schema_allows_nothing_extra():
    extra = _allowed() - set(FRAMEWORK_NAMES)
    assert not extra, f"accepted by the schema but never loaded: {sorted(extra)}"


@pytest.mark.parametrize("name", FRAMEWORK_NAMES)
def test_a_finding_can_cite_each_framework(name):
    f = Finding(
        title="t",
        severity="Low",
        description="d",
        evidence="e",
        framework=name,
        control_id="X-1",
        remediation="r",
    )
    assert f.framework == name


@pytest.mark.parametrize("raw,fw,cid", [
    ("CIS_BENCHMARKS CIS-8", "CIS_BENCHMARKS", "CIS-8"),
    ("OWASP_TOP10 A06:2025 (OWASP Top 10:2025)", "OWASP_TOP10", "A06:2025"),
    ("MITRE_ATTACK T1203 (ATT&CK v15.1)", "MITRE_ATTACK", "T1203"),
    ("PCI_DSS Req1", "PCI_DSS", "Req1"),
    ("NIST_800-53", "NIST_800-53", None),
])
def test_control_id_crammed_into_framework_is_split(raw, fw, cid):
    f = Finding(title="t", severity="Low", description="d", evidence="e",
                framework=raw, remediation="r")
    assert (f.framework, f.control_id) == (fw, cid)


def test_an_existing_control_id_is_not_overwritten():
    f = Finding(title="t", severity="Low", description="d", evidence="e",
                framework="PCI_DSS Req1", control_id="kept", remediation="r")
    assert f.control_id == "kept"
