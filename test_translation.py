"""Standalone verification script for multi-language translation via src.nlp_utils."""

import sys
from src.nlp_utils import SUPPORTED_LANGUAGES, translate_text_with_status

TEST_TEXT = "The government announced a new technology policy today to boost clean energy research."


def main():
    failures = 0
    for code, info in SUPPORTED_LANGUAGES.items():
        if code == "en":
            continue
        translated, status = translate_text_with_status(TEST_TEXT, target_language=code, source_language="en")
        ok = bool(translated) and status in ("ok", "ok_fallback", "ok_local_model")
        label = info[0]
        print(f"en -> {code} ({label}): [{status}] {translated}")
        if not ok:
            failures += 1
    print(f"\nCompleted {len(SUPPORTED_LANGUAGES) - 1} languages with {failures} failure(s).")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
