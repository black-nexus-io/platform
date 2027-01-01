from app.workspace_routes import _clean_run_task, _ensure_final_answer


def test_clean_run_task_hides_legacy_internal_instruction():
    task = "Review this answer more deeply\n\n[INTERNAL REVIEW INSTRUCTION: Run a full War Room review\nGENERAL REAL-WORLD REVIEW.]"
    assert _clean_run_task(task) == "Review this answer more deeply"


def test_final_answer_uses_draft_when_model_leaves_answer_empty():
    draft = "1. Start with the official cloud fundamentals course.\n2. Build a small project."
    output = "### THOUGHT PROCESS\n- Consolidate the sources.\n\n### ANSWER\n"
    result = _ensure_final_answer(output, draft)
    assert result.endswith(draft)


def test_final_answer_removes_duplicate_thought_process_tail():
    output = (
        "### THOUGHT PROCESS\n- Summarize sources.\n\n"
        "### ANSWER\nUse the resources below.\n\n"
        "### THOUGHT PROCESS\nRepeated hidden section."
    )
    result = _ensure_final_answer(output, "fallback")
    assert "Use the resources below." in result
    assert result.count("### THOUGHT PROCESS") == 1
    assert "Repeated hidden section" not in result
