"""Export the OpenAPI 3.1 contract without opening a database connection."""

from __future__ import annotations

from pathlib import Path

import yaml

from wellness_api.main import create_app

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "openapi.yaml"


def main() -> None:
    document = create_app().openapi()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        yaml.safe_dump(document, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
