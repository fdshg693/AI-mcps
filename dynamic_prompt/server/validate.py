"""手元の prompts/ を検証する。`PROMPTS_URI` は見ない。

Usage:
    uv run --package dynamic_prompt python mcps/dynamic_prompt/server/validate.py
"""

import sys

from dynamic_prompt.config_source import DEFAULT_LOCAL_PROMPTS_DIR, LocalConfigSource
from dynamic_prompt.config_validate import validate_source


def validate() -> list[str]:
    return validate_source(LocalConfigSource(DEFAULT_LOCAL_PROMPTS_DIR))


def main() -> None:
    errors = validate()
    if errors:
        print("VALIDATION FAILED:")
        for error in errors:
            print(f"  - {error}")
        sys.exit(1)
    print("OK: すべてのチェックに合格しました。")


if __name__ == "__main__":
    main()
