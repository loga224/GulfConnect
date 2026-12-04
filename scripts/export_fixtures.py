import json

from gateway.db import ROOT
from gateway.demo import bundle


def main():
    fixtures = ROOT / "fixtures"
    fixtures.mkdir(exist_ok=True)
    for name, value in {
        "lab-bundle": bundle(),
        "patient-enrollment": bundle(1, "abudhabi", True, False),
    }.items():
        (fixtures / (name + ".json")).write_text(
            json.dumps(value, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
