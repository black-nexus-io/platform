from app.workspace_routes import _clean_run_task, _ensure_final_answer, _is_simple_math_task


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


def test_simple_arithmetic_is_routed_to_fast():
    assert _is_simple_math_task("koliko je 18.450 * 0,21 + 340?")
    assert _is_simple_math_task("2 + 2")
    assert _is_simple_math_task("Calculate 12 * 8")


def test_complex_or_natural_language_tasks_stay_in_war_room():
    assert not _is_simple_math_task("Objasni mi zašto je 2 + 2 jednako 4.")
    assert not _is_simple_math_task("Plan a budget and calculate monthly costs: 120 + 80")
    assert not _is_simple_math_task("What is the best way to learn mathematics?")


def test_fast_math_completion_uses_pulse(monkeypatch):
    import asyncio
    from app import workspace_routes

    calls = []

    async def fake_chat(messages, model, temperature, max_tokens):
        calls.append((messages, model, temperature, max_tokens))
        return "Rezultat je 4.", 12, 4

    monkeypatch.setattr(workspace_routes, "_ollama_chat", fake_chat)
    result = asyncio.run(workspace_routes._fast_math_completion("2 + 2"))

    assert result == ("Rezultat je 4.", 12, 4)
    assert calls[0][1] == "Nexus 1 Pulse"
    assert calls[0][3] == 256
    assert "Calculate: 2 + 2" == calls[0][0][1]["content"]


def test_war_room_language_detection_and_lock():
    from app.workspace_routes import _detect_language, _language_lock

    assert _detect_language("Objasni kako radi BLACK NEXUS.") == "Serbian (Latin)"
    assert _detect_language("Објасни како ради систем.") == "Serbian (Cyrillic)"
    assert _detect_language("Explain how the system works.") == "English"
    lock = _language_lock("Serbian (Latin)")
    assert "detected_language=Serbian (Latin)" in lock
    assert "MUST be written entirely in Serbian (Latin)" in lock
