from typing import Any

import psycopg
from psycopg.types.json import Json

TURN_EXPECT = {
    "webSearchMin",
    "webSearchMax",
    "webSearchContains",
    "memoryEmpty",
    "memoryExcludes",
    "memoryIncludes",
    "knowledgeDetail",
    "replyExcludes",
}


class LabelRejected(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def _reject(status: int, detail: str) -> None:
    raise LabelRejected(status, detail)


def _scene_text(conn, trace_id: str) -> str:
    row = conn.execute(
        """
        SELECT btrim(user_text)
        FROM scenes
        WHERE trace_id = %s
          AND (session_id IS NULL OR session_id NOT LIKE 'eval:%%')
          AND btrim(coalesce(user_text, '')) <> ''
        ORDER BY at DESC
        LIMIT 1
        """,
        (trace_id,),
    ).fetchone()
    if row is None:
        _reject(400, "问句对不上")
    return row[0]


def _turn_expect(corpus: str, expect: dict[str, Any]) -> dict[str, Any]:
    if not expect or any(key not in TURN_EXPECT for key in expect):
        _reject(400, "标答不符合")
    detail = expect.get("knowledgeDetail")
    if detail is not None:
        allowed = {"无相关文档"} if corpus == "none" else {"已命中相关文档", "无相关文档"}
        if detail not in allowed:
            _reject(400, "标答不符合")
    for key in ("webSearchMin", "webSearchMax"):
        if key in expect and (not isinstance(expect[key], int) or isinstance(expect[key], bool) or expect[key] < 0):
            _reject(400, "标答不符合")
    for key in ("webSearchContains", "memoryExcludes", "memoryIncludes"):
        if key in expect and not isinstance(expect[key], str):
            _reject(400, "标答不符合")
    if "memoryEmpty" in expect and not isinstance(expect["memoryEmpty"], bool):
        _reject(400, "标答不符合")
    excludes = expect.get("replyExcludes")
    if excludes is not None:
        if isinstance(excludes, str):
            pass
        elif isinstance(excludes, list) and all(isinstance(item, str) and item for item in excludes):
            pass
        else:
            _reject(400, "标答不符合")
    return expect


def _kb_fields(conn, body: dict[str, Any], expect: dict[str, Any]) -> tuple[str | None, str | None, dict[str, Any]]:
    empty = expect.get("expectEmpty") is True
    title = body.get("docTitle")
    text = body.get("docText")
    if empty:
        if title or text or len(expect) != 1:
            _reject(400, "标答不符合")
        return None, None, {"expectEmpty": True}
    if not isinstance(title, str) or not title.strip() or expect.get("expectDocTitle") != title.strip():
        _reject(400, "标答不符合")
    title = title.strip()
    stored = conn.execute(
        """
        SELECT doc_text FROM eval_labels
        WHERE kind = 'kb' AND doc_title = %s AND coalesce(doc_text, '') <> ''
        LIMIT 1
        """,
        (title,),
    ).fetchone()
    if isinstance(text, str) and text.strip():
        body_text = text.strip()
    elif stored is not None:
        body_text = stored[0]
    else:
        _reject(400, "标答不符合")
    return title, body_text, {"expectDocTitle": title}


def create_label(conn, body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        _reject(400, "标答不符合")
    trace_id = body.get("traceId")
    kind = body.get("kind")
    text = body.get("text")
    if not isinstance(trace_id, str) or not trace_id or kind not in ("turn", "kb") or not isinstance(text, str):
        _reject(400, "标答不符合")
    if text != _scene_text(conn, trace_id):
        _reject(400, "问句对不上")
    expect = body.get("expect")
    if not isinstance(expect, dict) or not expect:
        _reject(400, "标答不符合")
    corpus = None
    workspace = None
    doc_title = None
    doc_text = None
    if kind == "turn":
        corpus = body.get("corpus")
        if corpus not in ("none", "mit6", "cat"):
            _reject(400, "标答不符合")
        workspace = body.get("workspace")
        if workspace not in (None, "desk"):
            _reject(400, "标答不符合")
        expect = _turn_expect(corpus, expect)
    else:
        doc_title, doc_text, expect = _kb_fields(conn, body, expect)
    label_id = f"{kind}-{trace_id}"
    try:
        conn.execute(
            """
            INSERT INTO eval_labels (id, trace_id, kind, text, expect, corpus, workspace, doc_title, doc_text)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (label_id, trace_id, kind, text, Json(expect), corpus, workspace, doc_title, doc_text),
        )
    except psycopg.errors.UniqueViolation:
        conn.rollback()
        _reject(409, "已经标过")
    conn.commit()
    return _row(
        conn.execute(
            """
            SELECT id, trace_id, kind, text, expect, corpus, workspace, doc_title, doc_text
            FROM eval_labels WHERE id = %s
            """,
            (label_id,),
        ).fetchone()
    )


def list_labels(conn) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT id, trace_id, kind, text, expect, corpus, workspace, doc_title, doc_text
        FROM eval_labels
        ORDER BY created_at, id
        """
    ).fetchall()
    return [_row(row) for row in rows]


def delete_label(conn, label_id: str) -> bool:
    deleted = conn.execute("DELETE FROM eval_labels WHERE id = %s", (label_id,)).rowcount
    conn.commit()
    return deleted > 0


def _row(row) -> dict[str, Any]:
    label_id, trace_id, kind, text, expect, corpus, workspace, doc_title, doc_text = row
    return {
        "id": label_id,
        "traceId": trace_id,
        "kind": kind,
        "text": text,
        "expect": expect,
        "corpus": corpus,
        "workspace": workspace,
        "docTitle": doc_title,
        "docText": doc_text,
    }
