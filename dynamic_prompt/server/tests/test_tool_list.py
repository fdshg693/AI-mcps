"""登録された MCP ツール名を固定する。

`dynamic_prompt.main` を import して一覧を取る。サブモジュールを直接 import すると、
入口が登録 import を忘れても通ってしまう。
"""

import asyncio

from fastmcp import Client

from dynamic_prompt.config import config_store
from dynamic_prompt.main import mcp

EXPECTED_TOOL_NAMES = {
    "determine_language",
    "get_instruction",
    "get_words",
    "save_words",
    "answer_words",
    "send_quiz",
    "get_quiz_results",
    "send_free_quiz",
    "reissue_quiz_link",
    "get_unscored_quizzes",
    "score_free_answers",
    "reload_config",
    "get_past_topics",
    "save_story_topic",
}


def _list_tools():
    async def _run():
        async with Client(mcp) as client:
            return await client.list_tools()

    return asyncio.run(_run())


def test_registered_tool_names():
    tools = _list_tools()
    assert {tool.name for tool in tools} == EXPECTED_TOOL_NAMES


def test_get_instruction_description_includes_instruction_names():
    tools = _list_tools()
    description = next(tool.description for tool in tools if tool.name == "get_instruction")
    for name in config_store.instructions:
        assert name in description
