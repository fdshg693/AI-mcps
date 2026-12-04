"""物語の話題の取得と保存。"""

from dynamic_prompt.mcp import mcp
from dynamic_prompt.repo import get_repo
from dynamic_prompt.session import caller_email, session


@mcp.tool
def get_past_topics(limit: int = 20) -> str:
    """
    Retrieve past story topics to avoid repetition when creating a new story.
    Requires determine_language to be called first.
    Call this BEFORE writing a new story so you can choose a fresh topic.

    limit : Maximum number of past topics to return (default 20, most recent first).
    """
    lang = session.lang.code
    topics = get_repo().topic.list_recent(lang, limit, owner=caller_email())

    if not topics:
        return "No past topics recorded yet. You are free to choose any topic."

    lines = ["Past story topics (most recent first):"]
    for t in topics:
        line = f"- {t['topic']}"
        if t["summary"]:
            line += f": {t['summary']}"
        lines.append(line)
    return "\n".join(lines)


@mcp.tool
def save_story_topic(topic: str, summary: str = "") -> str:
    """
    Save the topic of a story you just created, so future stories can avoid repeating the same topic.
    Requires determine_language to be called first.
    Call this AFTER creating a story.

    topic   : A short label for the story's topic (e.g. "weekend picnic", "space exploration").
    summary : Optional one-sentence summary of the story's plot.
    """
    lang = session.lang.code
    topic_text = topic.strip()
    if not topic_text:
        return "No topic provided."
    topic_id = get_repo().topic.save_topic(lang, topic_text, summary.strip(), owner=caller_email())
    return f"Topic saved (id={topic_id}): {topic_text}"
