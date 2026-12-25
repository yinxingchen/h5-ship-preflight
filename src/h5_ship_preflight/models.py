from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


@dataclass(frozen=True)
class Finding:
    rule_id: str
    severity: Severity
    message: str
    target: str = ""
    platform: str = "common"
    remediation: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "rule_id": self.rule_id,
            "severity": self.severity.value,
            "platform": self.platform,
            "message": self.message,
        }
        if self.target:
            payload["target"] = self.target
        if self.remediation:
            payload["remediation"] = self.remediation
        if self.details:
            payload["details"] = self.details
        return payload


@dataclass
class CheckReport:
    command: str
    input_path: str
    targets: list[str]
    findings: list[Finding] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.ERROR)

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.WARNING)

    @property
    def info_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.INFO)

    def passed(self, strict: bool = False) -> bool:
        if self.error_count > 0:
            return False
        if strict and self.warning_count > 0:
            return False
        return True

    def exit_code(self, strict: bool = False) -> int:
        if self.error_count > 0:
            return 1
        if strict and self.warning_count > 0:
            return 2
        return 0

    def add(
        self,
        rule_id: str,
        severity: Severity,
        message: str,
        *,
        target: str = "",
        platform: str = "common",
        remediation: str = "",
        details: dict[str, Any] | None = None,
    ) -> None:
        self.findings.append(
            Finding(
                rule_id=rule_id,
                severity=severity,
                message=message,
                target=target,
                platform=platform,
                remediation=remediation,
                details=details or {},
            )
        )

    def to_dict(self, strict: bool = False) -> dict[str, Any]:
        return {
            "tool": "h5-ship-preflight",
            "command": self.command,
            "input_path": self.input_path,
            "targets": self.targets,
            "passed": self.passed(strict=strict),
            "strict": strict,
            "exit_code": self.exit_code(strict=strict),
            "summary": {
                "errors": self.error_count,
                "warnings": self.warning_count,
                "infos": self.info_count,
                "total_findings": len(self.findings),
            },
            "metrics": self.metrics,
            "findings": [f.to_dict() for f in self.findings],
        }
