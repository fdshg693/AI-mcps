"""クイズの採点規則、問題の保存形、戻り値の形。保存先に依存しない純粋な関数。"""


def stored_question(index: int, question: dict) -> dict:
    """出題する 1 問を保存する形にする。回答と採点の欄は含まない。"""
    if question.get("question_type", "mc") == "free":
        return {
            "question_index": index,
            "question_text": question["question"],
            "question_type": "free",
            "choices": [],
            "correct_index": 0,
            "model_answer": question.get("model_answer", ""),
        }
    return {
        "question_index": index,
        "question_text": question["question"],
        "question_type": "mc",
        "choices": question["choices"],
        "correct_index": question["correct_index"],
        "model_answer": None,
    }


def grade_answer(question: dict, user_answer) -> dict:
    """1 問を採点し、提出結果の detail を返す。free は未採点のまま。"""
    if question.get("question_type") == "free":
        return {
            "question_index": question["question_index"],
            "question_text": question["question_text"],
            "question_type": "free",
            "user_answer_text": str(user_answer),
            "model_answer": question.get("model_answer") or "",
            "is_correct": None,
        }
    answer = int(user_answer)
    return {
        "question_index": question["question_index"],
        "question_text": question["question_text"],
        "question_type": "mc",
        "choices": question["choices"],
        "correct_index": question["correct_index"],
        "user_answer": answer,
        "is_correct": answer == question["correct_index"],
    }


def submit_result(session_id: int, total_count: int, details: list[dict]) -> dict:
    """回答提出の結果を返す。"""
    return {
        "session_id": session_id,
        "correct_count": sum(1 for d in details if d["is_correct"]),
        "total_count": total_count,
        "mc_total": sum(1 for d in details if d["question_type"] == "mc"),
        "has_free": any(d["question_type"] == "free" for d in details),
        "details": details,
    }


def quiz_payload(session: dict, questions: list[dict]) -> dict:
    """出題するクイズを、採点用の値を含めた形で返す。"""
    result_questions = []
    for q in questions:
        if (q.get("question_type") or "mc") == "free":
            result_questions.append({"question": q["question_text"], "question_type": "free"})
        else:
            result_questions.append(
                {
                    "question": q["question_text"],
                    "question_type": "mc",
                    "choices": q["choices"],
                    "correct_index": q["correct_index"],
                }
            )
    return {
        "session_id": session["id"],
        "lang": session["lang"],
        "title": session["title"],
        "slug": session.get("slug") or "",
        "questions": result_questions,
    }


def _recent_question(question: dict) -> dict:
    is_correct = question.get("is_correct")
    if (question.get("question_type") or "mc") == "free":
        return {
            "index": question["question_index"],
            "question_text": question["question_text"],
            "question_type": "free",
            "model_answer": question.get("model_answer") or "",
            "user_answer_text": question.get("user_answer_text") or "",
            "is_correct": bool(is_correct) if is_correct is not None else None,
        }
    choices = question["choices"]
    user_answer = question.get("user_answer")
    return {
        "index": question["question_index"],
        "question_text": question["question_text"],
        "question_type": "mc",
        "correct_choice": choices[question["correct_index"]],
        "user_choice": choices[user_answer] if user_answer is not None else "(未回答)",
        "is_correct": bool(is_correct),
    }


def recent_result(session_id, title, submitted_at, scored_at, questions: list[dict]) -> dict:
    """完了済みクイズ 1 件の結果を返す。"""
    return {
        "session_id": session_id,
        "title": title,
        "submitted_at": submitted_at,
        "scored_at": scored_at,
        "correct_count": sum(1 for q in questions if q.get("is_correct")),
        "total_count": len(questions),
        "questions": [_recent_question(q) for q in questions],
    }


def unscored_result(session_id, title, submitted_at, questions: list[dict]) -> dict:
    """未採点の自由回答を持つクイズ 1 件を返す。``questions`` は free の問題だけ。"""
    return {
        "session_id": session_id,
        "title": title,
        "submitted_at": submitted_at,
        "questions": [
            {
                "question_index": q["question_index"],
                "question_text": q["question_text"],
                "model_answer": q.get("model_answer") or "",
                "user_answer_text": q.get("user_answer_text") or "",
                "is_correct": (bool(q["is_correct"]) if q.get("is_correct") is not None else None),
            }
            for q in questions
        ],
    }
