from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, model_validator

SeverityLevel = Literal["Critical", "High", "Medium", "Low", "Informational"]
# Must stay in step with FRAMEWORK_NAMES in core/frameworks/__init__.py.
# A finding citing a loaded framework that is missing here fails validation
# and throws away the whole report, not just that finding.
FrameworkName = Literal[
    "NIST_CSF",
    "OWASP_TOP10",
    "CIS_CONTROLS",
    "MITRE_ATTACK",
    "CIS_BENCHMARKS",
    "ISO_27001",
    "PCI_DSS",
    "SOC_2",
    "GDPR",
    "HIPAA",
    "NIST_800-53",
    "CWE_TOP25",
]


class Finding(BaseModel):
    @model_validator(mode="before")
    @classmethod
    def _split_framework(cls, data):
        """Models answer this field as "PCI_DSS Req1" about half the time, which
        fails the Literal and throws away the whole report. Keep the framework
        name and move the rest into control_id, which is where it belongs."""
        if not isinstance(data, dict):
            return data
        fw = data.get("framework")
        if not isinstance(fw, str) or not fw.strip():
            return data
        head, _, tail = fw.strip().partition(" ")
        data["framework"] = head.rstrip(",;:")
        if tail.strip() and not str(data.get("control_id") or "").strip():
            data["control_id"] = tail.split()[0].strip("(),;:")
        return data

    title: str
    severity: SeverityLevel
    description: str
    evidence: str = Field(description="Quoted or paraphrased evidence from the source document")
    source_file: Optional[str] = None
    framework: Optional[FrameworkName] = None
    control_id: Optional[str] = None
    remediation: str


class SecurityReport(BaseModel):
    title: str
    client_context: str = Field(description="One-paragraph summary of what was reviewed")
    scope: str
    executive_summary: str
    findings: List[Finding]
    overall_risk_rating: SeverityLevel
    recommendations_summary: List[str]
    diagram: Optional[str] = Field(default=None, description="Optional mermaid flowchart source describing the client architecture or data flow")

SEVERITY_ORDER = ["Critical", "High", "Medium", "Low", "Informational"]


def severity_counts(report: SecurityReport) -> Dict[str, int]:
    counts = {sev: 0 for sev in SEVERITY_ORDER}
    for finding in report.findings:
        if finding.severity in counts:
            counts[finding.severity] += 1
    return counts


def framework_counts(report: SecurityReport) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for finding in report.findings:
        if finding.framework:
            counts[finding.framework] = counts.get(finding.framework, 0) + 1
    return counts
