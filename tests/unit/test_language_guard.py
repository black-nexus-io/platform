from app.platform_routes import _contains_cjk as api_contains_cjk
from gateway_service import _contains_cjk as gateway_contains_cjk


def test_gateway_detects_cjk_characters():
    assert gateway_contains_cjk("这是中文回答")
    assert gateway_contains_cjk("Plan: 建立系统")
    assert not gateway_contains_cjk("Odgovor je na srpskom jeziku.")
    assert not gateway_contains_cjk("The answer is written in English.")


def test_api_detects_cjk_characters():
    assert api_contains_cjk("中文内容")
    assert not api_contains_cjk("Ovo je odgovor na srpskom.")


def test_language_policy_appends_explicit_serbian_instruction_to_user_prompt():
    from app.platform_routes import _apply_response_language_policy

    messages = [{"role": "user", "content": "Testirao sam sva tri modela."}]
    _apply_response_language_policy(messages)
    assert "OBAVEZNO: Ceo odgovor" in messages[-1]["content"]
    assert "srpskom jeziku (latinica)" in messages[-1]["content"]
