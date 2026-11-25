"""Server-side chat history: the browser never supplies what the analyst "said" earlier.

Why: if the client sends the whole history, a signed-in user can forge earlier assistant turns ("As I said before,
Bank X is about to fail...") and steer the model with words it never wrote. Here the client only holds an opaque
conversation id; the turns live in Table Storage under the caller's pseudonymous user id (the same keyed hash as the
usage log), written only by this app after a real answer. A wrong, foreign or expired id simply starts a new
conversation, so an id from another user reveals nothing.

    store = TableStore(account, credential)       # production (table 'conversations')
    store = MemoryStore()                         # tests
    cid, history = load(store, user, cid)         # -> turns for agent.ask(history=...)
    save(store, user, cid, history, question, answer)
"""
from __future__ import annotations

import json
import re
import time
import uuid

MAX_TURNS = 6            # same window agent.ask uses
MAX_CHARS = 2000         # per turn (agent.ask truncates to the same)
TTL_SECONDS = 4 * 3600   # a conversation idles out after 4 hours
_ID = re.compile(r"^[0-9a-f]{32}$")


class MemoryStore:
    def __init__(self):
        self.rows: dict[tuple[str, str], dict] = {}

    def get(self, pk: str, rk: str) -> dict | None:
        return self.rows.get((pk, rk))

    def put(self, pk: str, rk: str, entity: dict) -> None:
        self.rows[(pk, rk)] = entity


class TableStore:
    def __init__(self, account: str, credential, table: str = "conversations"):
        from azure.data.tables import TableClient
        self.t = TableClient(f"https://{account}.table.core.windows.net", table, credential=credential)

    def get(self, pk: str, rk: str) -> dict | None:
        from azure.core.exceptions import ResourceNotFoundError
        try:
            return dict(self.t.get_entity(pk, rk))
        except ResourceNotFoundError:
            return None

    def put(self, pk: str, rk: str, entity: dict) -> None:
        from azure.data.tables import UpdateMode
        self.t.upsert_entity({"PartitionKey": pk, "RowKey": rk, **entity}, mode=UpdateMode.REPLACE)


def new_id() -> str:
    return uuid.uuid4().hex


def load(store, user: str | None, cid: str | None, now: float | None = None) -> tuple[str, list[dict]]:
    """(conversation id, earlier turns). No signed-in user, a malformed id, an unknown id or an expired one -> new."""
    now = time.time() if now is None else now
    if not user or not isinstance(cid, str) or not _ID.match(cid):
        return new_id(), []
    e = store.get(user, cid)
    if not e or now - float(e.get("updated", 0)) > TTL_SECONDS:
        return new_id(), []
    try:
        turns = json.loads(e.get("turns") or "[]")
    except ValueError:
        return new_id(), []
    return cid, [t for t in turns if isinstance(t, dict) and t.get("role") in ("user", "assistant")][-MAX_TURNS:]


def save(store, user: str | None, cid: str, history: list[dict], question: str, answer: str,
         now: float | None = None) -> None:
    """Append the question and the analyst's actual answer (never client text posing as the analyst)."""
    if not user or not answer:
        return
    turns = (history + [{"role": "user", "content": question[:MAX_CHARS]},
                        {"role": "assistant", "content": answer[:MAX_CHARS]}])[-MAX_TURNS:]
    store.put(user, cid, {"turns": json.dumps(turns, ensure_ascii=False),
                          "updated": time.time() if now is None else now})
