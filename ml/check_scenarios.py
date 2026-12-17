"""Illustrative inference checks on hand-authored examples outside the benchmark corpus."""

import json
from pathlib import Path

from app.services.inference import ModelRegistry, analyse

SCENARIOS = (
    (
        "SMS social coordination",
        "message",
        {"text": "I left a notebook at your desk. Can we meet after class?"},
    ),
    (
        "SMS unsolicited reward",
        "message",
        {"text": "You won a prize. Claim your reward today through our team."},
    ),
    (
        "Routine job posting",
        "job",
        {
            "title": "Library assistant",
            "company": "Example University",
            "description": "Support desk appointments and catalogue returns. Applications close Monday.",
        },
    ),
    (
        "Recruitment fee request",
        "job",
        {
            "title": "Remote assistant",
            "description": "Pay the onboarding fee now. Direct joining with no interview.",
        },
    ),
    (
        "Routine email",
        "email",
        {"subject": "Room booking", "body": "I booked room B for our discussion tomorrow."},
    ),
    (
        "Email credential request",
        "email",
        {
            "subject": "Account notice",
            "body": "Confirm your password immediately or your account will be suspended.",
        },
    ),
    ("Reserved example domain", "url", {"url": "https://www.example.org/manual"}),
    (
        "Constructed domain with credential terms",
        "url",
        {"url": "https://account-verify-991.invalid/login"},
    ),
    (
        "UPI refund approval request",
        "upi",
        {"text": "Approve a collect request now to receive your refund."},
    ),
)


def main():
    root = Path(__file__).resolve().parent
    registry = ModelRegistry(root / "artifacts")
    runs = []
    for name, scanner, inputs in SCENARIOS:
        result, _ = analyse(scanner, inputs, registry)
        runs.append(
            {
                "scenario": name,
                "scanner": scanner,
                "risk_score": result["risk_score"],
                "risk_level": result["risk_level"],
                "model_probability": result["model_probability"],
                "model_flagged": result["model_flagged"],
                "model_version": result["model_version"],
                "rule_indicators": [rule["name"] for rule in result["indicators"]],
            }
        )
    report = {
        "scope": "Synthetic demonstration and model-behavior checks. No population accuracy estimate.",
        "results": runs,
    }
    (root / "evaluation" / "synthetic_scenarios.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
