from hoshimi.mapping import operation_name, retrieval_source


def test_maps_known_spans_and_keeps_the_rest():
    assert operation_name("span", {"span": "turn"}) == "invoke_agent"
    assert operation_name("span", {"span": "model"}) == "inference"
    assert operation_name("model_result", {}) == "inference"
    assert operation_name("span", {"span": "tool"}) == "execute_tool"
    assert operation_name("span", {"span": "memory_extract"}) == "memory"
    assert operation_name("span", {"span": "tts"}) == "tts"
    assert operation_name("feature", {"feature": "wake"}) is None


def test_retrieval_source():
    assert retrieval_source({"span": "knowledge"}) == "knowledge"
    assert retrieval_source({"span": "memory_retrieve"}) == "memory"
    assert retrieval_source({"span": "web_search"}) == "web"
    assert retrieval_source({"span": "turn"}) is None
