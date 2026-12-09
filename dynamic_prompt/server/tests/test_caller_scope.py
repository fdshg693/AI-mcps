"""呼び出し元のメールで、語彙・クイズ・話題が分かれること。学習言語は接続ごと。

メールは ``dynamic_prompt.session.get_access_token`` を差し替えて与える。
ツール関数を直接呼ぶときの学習言語は ``session._outside_lang``。
"""

import asyncio
import json

import pytest
from fastmcp import Client
from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.auth.providers.google import GoogleTokenVerifier

import dynamic_prompt.session as session_mod
from dynamic_prompt.main import EmailAllowlistGoogleTokenVerifier, mcp, parse_allowed_emails
from dynamic_prompt.models import Language
from dynamic_prompt.repo import get_repo
from dynamic_prompt.session import caller_email, session
from dynamic_prompt.tools import instruction, quiz, topic, vocab

ALICE = "alice@example.com"
BOB = "bob@example.com"


def _token(email: str | None) -> AccessToken:
    claims = {} if email is None else {"email": email}
    return AccessToken(token="t", client_id="c", scopes=[], claims=claims)


@pytest.fixture
def as_caller(monkeypatch: pytest.MonkeyPatch):
    """``as_caller(email)`` でそのメールの呼び出しにする。``None`` はトークン無し。"""

    def _set(email: str | None) -> None:
        token = None if email is None else _token(email)
        monkeypatch.setattr(session_mod, "get_access_token", lambda: token)

    _set(None)
    return _set


@pytest.fixture(autouse=True)
def english(monkeypatch: pytest.MonkeyPatch):
    previous = session._outside_lang
    session.lang = Language(code="en", label="English")
    monkeypatch.setattr(quiz, "push_quiz", lambda data: None)
    monkeypatch.delenv("TRANSPORT", raising=False)
    yield
    session._outside_lang = previous


def _mc_quiz() -> str:
    return json.dumps([{"question": "Q", "choices": ["A", "B"], "correct_index": 0}])


def _session_id(text: str) -> int:
    line = next(line for line in text.splitlines() if line.startswith("Session ID: "))
    return int(line.split(": ")[1])


class TestCallerEmail:
    def test_no_token_is_empty(self, as_caller):
        as_caller(None)
        assert caller_email() == ""

    def test_lowercases(self, as_caller):
        as_caller("Alice@Example.COM")
        assert caller_email() == ALICE

    def test_token_without_email_is_empty(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(session_mod, "get_access_token", lambda: _token(None))
        assert caller_email() == ""


class TestVocabByOwner:
    def test_two_emails_do_not_see_each_other(self, as_caller):
        as_caller(ALICE)
        vocab.save_words("apple")
        as_caller(BOB)
        assert vocab.get_words() == "No words available for review."
        vocab.save_words("banana")
        assert "banana" in vocab.get_words()
        assert "apple" not in vocab.get_words()
        as_caller(ALICE)
        words = vocab.get_words()
        assert "apple" in words
        assert "banana" not in words

    def test_same_word_is_kept_per_owner(self, as_caller):
        as_caller(ALICE)
        vocab.save_words("apple", context="alice ctx")
        as_caller(BOB)
        vocab.save_words("apple", context="bob ctx")
        owners = {(r["owner"], r["context"]) for r in get_repo().vocab.list_for_admin()}
        assert owners == {(ALICE, "alice ctx"), (BOB, "bob ctx")}

    def test_answers_only_touch_own_rows(self, as_caller):
        as_caller(ALICE)
        vocab.save_words("apple")
        as_caller(BOB)
        vocab.answer_words(incorrect="apple")
        rows = get_repo().vocab.list_for_admin()
        assert [(r["owner"], r["status"]) for r in rows] == [(ALICE, "unlearned")]

    def test_no_email_writes_empty_owner_and_ignores_email_rows(self, as_caller):
        as_caller(ALICE)
        vocab.save_words("apple")
        as_caller(None)
        assert vocab.get_words() == "No words available for review."
        vocab.save_words("cherry")
        owners = {r["word"]: r["owner"] for r in get_repo().vocab.list_for_admin()}
        assert owners == {"apple": ALICE, "cherry": ""}


class TestTopicByOwner:
    def test_two_emails_do_not_see_each_other(self, as_caller):
        as_caller(ALICE)
        topic.save_story_topic("picnic")
        as_caller(BOB)
        assert topic.get_past_topics().startswith("No past topics")
        as_caller(ALICE)
        assert "picnic" in topic.get_past_topics()


class TestQuizByOwner:
    def test_other_owner_cannot_reissue_or_score(self, as_caller):
        as_caller(ALICE)
        sid = _session_id(
            quiz.send_free_quiz("Free", json.dumps([{"question": "Q", "model_answer": "A"}]))
        )
        as_caller(BOB)
        assert quiz.reissue_quiz_link(sid) == f"No quiz session {sid}."
        scores = json.dumps([{"question_index": 0, "is_correct": True}])
        assert quiz.score_free_answers(sid, scores) == f"No quiz session {sid}."
        as_caller(ALICE)
        assert quiz.reissue_quiz_link(sid).startswith("URL: ")

    def test_results_are_per_owner(self, as_caller):
        as_caller(ALICE)
        sid = _session_id(quiz.send_quiz("Mine", _mc_quiz()))
        get_repo().quiz.submit_answers(sid, [0], owner=ALICE)
        as_caller(BOB)
        assert quiz.get_quiz_results() == "No completed quizzes found."
        as_caller(ALICE)
        assert "Mine" in quiz.get_quiz_results()

    def test_session_owner_is_caller(self, as_caller):
        as_caller(ALICE)
        quiz.send_quiz("Mine", _mc_quiz())
        as_caller(None)
        quiz.send_quiz("Local", _mc_quiz())
        owners = {s["title"]: s["owner"] for s in get_repo().quiz.list_session_summaries()}
        assert owners == {"Mine": ALICE, "Local": ""}


class TestReloadConfig:
    @pytest.fixture(autouse=True)
    def fake_reload(self, monkeypatch: pytest.MonkeyPatch):
        calls: list[str] = []
        monkeypatch.setattr(instruction.config_store, "reload", lambda: calls.append("reload"))
        return calls

    def test_no_email_reloads(self, as_caller, fake_reload, monkeypatch):
        monkeypatch.delenv("ADMIN_EMAIL", raising=False)
        as_caller(None)
        assert instruction.reload_config().startswith("Reloaded at ")
        assert fake_reload == ["reload"]

    def test_learner_is_rejected(self, as_caller, fake_reload, monkeypatch):
        monkeypatch.setenv("ADMIN_EMAIL", ALICE)
        as_caller(BOB)
        assert instruction.reload_config() == "reload_config is restricted to the administrator."
        assert fake_reload == []

    def test_empty_admin_email_rejects_every_email(self, as_caller, fake_reload, monkeypatch):
        monkeypatch.setenv("ADMIN_EMAIL", "")
        as_caller(ALICE)
        assert instruction.reload_config() == "reload_config is restricted to the administrator."
        assert fake_reload == []

    def test_admin_reloads_case_insensitively(self, as_caller, fake_reload, monkeypatch):
        monkeypatch.setenv("ADMIN_EMAIL", " Alice@Example.com ")
        as_caller(ALICE)
        assert instruction.reload_config().startswith("Reloaded at ")
        assert fake_reload == ["reload"]


class TestLanguagePerConnection:
    def test_two_clients_keep_their_own_language(self):
        async def _run():
            async with Client(mcp) as a, Client(mcp) as b:
                await a.call_tool("determine_language", {"language": "en"})
                await b.call_tool("determine_language", {"language": "fr"})
                ra = await a.call_tool("get_instruction", {"name": "general"})
                rb = await b.call_tool("get_instruction", {"name": "general"})
                return ra.content[0].text, rb.content[0].text

        text_a, text_b = asyncio.run(_run())
        assert "learn English" in text_a and "learn French" not in text_a
        assert "learn French" in text_b and "learn English" not in text_b

    def test_new_client_has_no_language(self):
        async def _run():
            async with Client(mcp) as a:
                await a.call_tool("determine_language", {"language": "en"})
            async with Client(mcp) as b:
                return await b.call_tool("get_words", {}, raise_on_error=False)

        result = asyncio.run(_run())
        assert result.is_error
        assert "not determined yet" in result.content[0].text


class TestAllowlistVerifier:
    @pytest.fixture
    def upstream(self, monkeypatch: pytest.MonkeyPatch):
        """親クラスの Google 検証を、渡したメールのトークンで通す。"""
        holder: dict[str, str | None] = {"email": ALICE}

        async def _verify(self, token: str):
            return _token(holder["email"])

        monkeypatch.setattr(GoogleTokenVerifier, "verify_token", _verify)
        return holder

    def _verify(self, allowed: set[str]):
        verifier = EmailAllowlistGoogleTokenVerifier(allowed_emails=allowed)
        return asyncio.run(verifier.verify_token("raw"))

    def test_empty_allowlist_rejects_verified_account(self, upstream):
        assert self._verify(set()) is None

    def test_listed_email_passes_case_insensitively(self, upstream):
        upstream["email"] = "Alice@Example.com"
        assert self._verify(parse_allowed_emails(" ALICE@example.com , ")) is not None

    def test_unlisted_email_is_rejected(self, upstream):
        upstream["email"] = BOB
        assert self._verify({ALICE}) is None

    def test_parse_drops_blanks(self):
        assert parse_allowed_emails("") == set()
        assert parse_allowed_emails(" , ") == set()
        assert parse_allowed_emails("A@x.com,b@x.com") == {"a@x.com", "b@x.com"}
