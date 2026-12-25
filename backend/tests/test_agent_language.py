from app.agents.language import detect_response_style


def test_detects_arabic_script():
    assert detect_response_style("ممكن تشرحلي ده؟").startswith("Arabic")


def test_detects_english():
    assert detect_response_style("Can you explain this clearly?") == "English"


def test_detects_egyptian_franco_with_transliterated_words():
    style = detect_response_style("ana 3ayez afham el fekra de")
    assert style.startswith("Franco-Arabic")


def test_detects_franco_using_arabizi_digits():
    assert detect_response_style("ezayak 3amel eh?").startswith("Franco-Arabic")


def test_ambiguous_acknowledgement_inherits_last_user_style():
    history = [
        {"role": "user", "content": "ana 3ayez afham el fekra"},
        {"role": "assistant", "content": "Astra response"},
    ]
    assert detect_response_style("ok", history).startswith("Franco-Arabic")


def test_short_numeric_followup_inherits_arabic_style():
    history = [{"role": "user", "content": "اشرحلي الفكرة دي"}]
    assert detect_response_style("123", history).startswith("Arabic")


def test_explicit_language_switch_overrides_history():
    history = [{"role": "user", "content": "ana 3ayez afham"}]
    assert detect_response_style("Please explain in English", history) == "English"


def test_franco_style_is_not_confused_with_english_sentence():
    assert detect_response_style("Can you explain how this works?") == "English"


def test_response_language_compatibility_helper_supports_franco():
    from app.agents.graph import response_language
    assert response_language("ana 3ayez afham") == "Franco-Arabic"


def test_document_context_must_not_replace_original_user_language():
    import inspect
    from app.agents.graph import agent_node, coordinator_node
    for node in (agent_node, coordinator_node):
        source = inspect.getsource(node)
        assert 'state.get("original_user_message") or' in source
