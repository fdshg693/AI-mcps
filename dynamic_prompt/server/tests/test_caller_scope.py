"""呼び出し元のメールで、語彙・クイズ・話題が分かれること。学習言語は引数で渡す。

メールは ``dynamic_prompt.session.get_access_token`` を差し替えて与える。
"""

import asyncio
import json

import pytest
from fastmcp import Client
from fastmcp.server.auth.auth import AccessToken
from fastmcp.server.auth.providers.google import GoogleTokenVerifier

import dynamic_prompt.session as session_mod
from dynamic_prompt.main import EmailAllowlistGoogleTokenVerifier, mcp, parse_allowed_emails
from dynamic_prompt.repo import get_repo
from dynamic_prompt.session import caller_email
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
def no_push(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(quiz, "push_quiz", lambda data: None)
    monkeypatch.delenv("TRANSPORT", raising=False)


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
        vocab.save_words("en", "apple")
        as_caller(BOB)
        assert vocab.get_words("en") == "No words available for review."
        vocab.save_words("en", "banana")
        assert "banana" in vocab.get_words("en")
        assert "apple" not in vocab.get_words("en")
        as_caller(ALICE)
        words = vocab.get_words("en")
        assert "apple" in words
        assert "banana" not in words

    def test_same_word_is_kept_per_owner(self, as_caller):
        as_caller(ALICE)
        vocab.save_words("en", "apple", context="alice ctx")
        as_caller(BOB)
        vocab.save_words("en", "apple", context="bob ctx")
        owners = {(r["owner"], r["context"]) for r in get_repo().vocab.list_for_admin()}
        assert owners == {(ALICE, "alice ctx"), (BOB, "bob ctx")}

    def test_answers_only_touch_own_rows(self, as_caller):
        as_caller(ALICE)
        vocab.save_words("en", "apple")
        as_caller(BOB)
        vocab.answer_words("en", incorrect="apple")
        rows = get_repo().vocab.list_for_admin()
        assert [(r["owner"], r["status"]) for r in rows] == [(ALICE, "unlearned")]

    def test_no_email_writes_empty_owner_and_ignores_email_rows(self, as_caller):
        as_caller(ALICE)
        vocab.save_words("en", "apple")
        as_caller(None)
        assert vocab.get_words("en") == "No words available for review."
        vocab.save_words("en", "cherry")
        owners = {r["word"]: r["owner"] for r in get_repo().vocab.list_for_admin()}
        assert owners == {"apple": ALICE, "cherry": ""}


class TestTopicByOwner:
    def test_two_emails_do_not_see_each_other(self, as_caller):
        as_caller(ALICE)
        topic.save_story_topic("en", "picnic")
        as_caller(BOB)
        assert topic.get_past_topics("en").startswith("No past topics")
        as_caller(ALICE)
        assert "picnic" in topic.get_past_topics("en")


class TestQuizByOwner:
    def test_other_owner_cannot_reissue_or_score(self, as_caller):
        as_caller(ALICE)
        sid = _session_id(
            quiz.send_free_quiz("en", "Free", json.dumps([{"question": "Q", "model_answer": "A"}]))
        )
        as_caller(BOB)
        assert quiz.reissue_quiz_link(sid) == f"No quiz session {sid}."
        scores = json.dumps([{"question_index": 0, "is_correct": True}])
        assert quiz.score_free_answers(sid, scores) == f"No quiz session {sid}."
        as_caller(ALICE)
        assert quiz.reissue_quiz_link(sid).startswith("URL: ")

    def test_results_are_per_owner(self, as_caller):
        as_caller(ALICE)
        sid = _session_id(quiz.send_quiz("en", "Mine", _mc_quiz()))
        get_repo().quiz.submit_answers(sid, [0], owner=ALICE)
        as_caller(BOB)
        assert quiz.get_quiz_results("en") == "No completed quizzes found."
        as_caller(ALICE)
        assert "Mine" in quiz.get_quiz_results("en")

    def test_session_owner_is_caller(self, as_caller):
        as_caller(ALICE)
        quiz.send_quiz("en", "Mine", _mc_quiz())
        as_caller(None)
        quiz.send_quiz("en", "Local", _mc_quiz())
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


@pytest.mark.parametrize("mode", ["legacy", "auto"])
class TestLanguagePerCall:
    """言語は呼び出しごとに渡す。古いプロトコル（legacy）と既定（auto）の両方で通す。"""

    def test_calls_on_one_connection_do_not_mix(self, as_caller, mode):
        async def _run():
            async with Client(mcp, mode=mode) as c:
                await c.call_tool("save_words", {"language": "en", "words": "apple"})
                await c.call_tool("save_words", {"language": "French", "words": "pomme"})
                out = []
                for language in ("English", "fr"):
                    guide = await c.call_tool(
                        "get_instruction", {"name": "general", "language": language}
                    )
                    words = await c.call_tool("get_words", {"language": language})
                    out.append((guide.content[0].text, words.content[0].text))
                return out

        (guide_en, words_en), (guide_fr, words_fr) = asyncio.run(_run())
        assert "learn English" in guide_en and "learn French" in guide_fr
        assert "apple" in words_en and "pomme" not in words_en
        assert "pomme" in words_fr and "apple" not in words_fr

    def test_determine_language_returns_the_code_and_keeps_nothing(self, mode):
        async def _run():
            async with Client(mcp, mode=mode) as c:
                chosen = await c.call_tool("determine_language", {"language": "French"})
                words = await c.call_tool("get_words", {}, raise_on_error=False)
                guide = await c.call_tool("get_instruction", {"name": "general"})
                return chosen, words, guide

        chosen, words, guide = asyncio.run(_run())
        assert 'language="fr"' in chosen.content[0].text
        assert words.is_error
        assert "requires a language" in guide.content[0].text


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
