SPAN_OPERATION = {
    "turn": "invoke_agent",
    "model": "inference",
    "tool": "execute_tool",
    "knowledge": "retrieval",
    "memory_retrieve": "retrieval",
    "web_search": "retrieval",
    "memory_extract": "memory",
}

RETRIEVAL_SOURCE = {
    "knowledge": "knowledge",
    "memory_retrieve": "memory",
    "web_search": "web",
}


def operation_name(name: str, props: dict) -> str | None:
    if name == "model_result":
        return "inference"
    if name != "span":
        return None
    span = props.get("span")
    if not isinstance(span, str) or not span:
        return None
    return SPAN_OPERATION.get(span, span)


def retrieval_source(props: dict) -> str | None:
    span = props.get("span")
    if not isinstance(span, str):
        return None
    return RETRIEVAL_SOURCE.get(span)
