"""語彙の取得、保存、正誤の記録。"""

from dynamic_prompt.config import config_store
from dynamic_prompt.language import resolve_language
from dynamic_prompt.mcp import mcp
from dynamic_prompt.repo import get_repo
from dynamic_prompt.repo.base import (
    STATUS_MEMORY_TEST,
    STATUS_UNLEARNED,
    STATUS_WRONG,
)
from dynamic_prompt.session import caller_email

_STATUS_LABEL = {
    STATUS_UNLEARNED: "new",
    STATUS_WRONG: "needs practice",
    STATUS_MEMORY_TEST: "review",
}


@mcp.tool
def get_words(language: str) -> str:
    """
    Retrieve random words available for review or quiz use.
    Returns word, status, and context for each word.
    The number of words returned is configured in app_config.yaml.

    language : The code returned by determine_language (e.g. "fr").
    """
    lang = resolve_language(language).code
    period = config_store.user_config.memory_test_period_hours
    limit = config_store.app_config.vocab_get_limit

    rows = get_repo().vocab.get_review_pool(lang, limit, period, owner=caller_email())

    if not rows:
        return "No words available for review."
    lines = []
    for row in rows:
        w, ctx, status = row["word"], row["context"], row["status"]
        label = _STATUS_LABEL.get(status, status)
        line = f"- {w} [{label}]"
        if ctx:
            line += f" (context: {ctx})"
        lines.append(line)
    return "\n".join(lines)


@mcp.tool
def save_words(language: str, words: str, context: str = "") -> str:
    """
    Save multiple words to the vocabulary list at once.
    If a word already exists, only the context is updated (status is preserved).

    language : The code returned by determine_language (e.g. "fr").
    words   : Comma-separated list of words (e.g. "apple, banana, cherry").
    context : Optional shared context for all words (e.g. the sentence they appeared in).
    """
    lang = resolve_language(language).code
    items = [w.strip() for w in words.split(",") if w.strip()]
    if not items:
        return "No words provided."

    saved = get_repo().vocab.save_words(lang, items, context, owner=caller_email())

    if not saved:
        return "No valid words to save."
    return f"Saved {len(saved)} word(s): {', '.join(saved)}"


@mcp.tool
def answer_words(language: str, correct: str = "", incorrect: str = "") -> str:
    """
    Record quiz results for multiple words at once.
    Status transitions are applied automatically per word.

    Words have three status levels:
    - "new": Correct → removed. Wrong → "needs practice".
    - "needs practice": Correct → "review". Wrong → stays.
    - "review": Correct → fully learned (removed). Wrong → back to "needs practice".

    language  : The code returned by determine_language (e.g. "fr").
    correct   : Comma-separated list of words the user answered correctly (e.g. "apple, banana").
    incorrect : Comma-separated list of words the user answered incorrectly (e.g. "cherry, durian").
    """
    lang = resolve_language(language).code
    correct_words = [w.strip() for w in correct.split(",") if w.strip()]
    incorrect_words = [w.strip() for w in incorrect.split(",") if w.strip()]

    if not correct_words and not incorrect_words:
        return "No words provided."

    results = get_repo().vocab.process_answers(
        lang, correct_words, incorrect_words, owner=caller_email()
    )

    return "\n".join(results)
