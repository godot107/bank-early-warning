"""Bank Risk Analyst chat: the web front end for the bank-risk-analyst Foundry agent (src/agent.py).

One Azure Functions app (Flex Consumption, Python 3.12):
    GET  /analyst      the chat page (static/index.html); the Power BI page links here
    POST /api/ask      {"question": "...", "conversation": "<id from the last answer>"} -> answer, conversation, checks, cost
                       Earlier turns are kept server-side (app/conversation.py); a client-sent "history" is ignored,
                       so nobody can forge what the analyst "said" before.
    GET  /api/health
Sign-in: App Service Authentication (Entra ID) in front of every route.
Identity to Azure: the app's managed identity (Foundry agent, Azure SQL read-only user on schema ews, app storage).
Cost control: per-user daily question cap (ASK_DAILY_QUESTIONS) counted in Table Storage.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
from pathlib import Path

import azure.functions as func

import conversation

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)   # Entra auth is enforced by the platform
_local = threading.local()
PAGE = (Path(__file__).parent / "static" / "index.html").read_text()
MAX_Q = 600
DAILY = int(os.environ.get("ASK_DAILY_QUESTIONS", "30"))
SALT = os.environ.get("ASK_LOG_SALT", "")
CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "frame-ancestors 'none'")


def pid(uid: str | None) -> str | None:
    return None if not uid else hashlib.sha256(f"{SALT}:{uid}".encode()).hexdigest()[:16]


def _credential():
    c = getattr(_local, "cred", None)
    if c is None:
        from azure.identity import DefaultAzureCredential
        c = _local.cred = DefaultAzureCredential()
    return c


def _conversations():
    s = getattr(_local, "conversations", None)
    if s is None:
        s = _local.conversations = conversation.TableStore(os.environ["APP_STORAGE_ACCOUNT"], _credential())
    return s


def _conn():
    from common import connect_sql
    c = getattr(_local, "conn", None)
    if c is not None:
        try:
            cur = c.cursor()
            cur.execute("SELECT 1")
            cur.fetchall()
        except Exception:  # noqa: BLE001 - paused database dropped the connection
            c = None
    if c is None:
        c = _local.conn = connect_sql(retries=6, wait=15)
    return c


def _count_question(uid: str | None) -> int:
    from azure.core import MatchConditions
    from azure.data.tables import TableClient
    t = TableClient(f"https://{os.environ['APP_STORAGE_ACCOUNT']}.table.core.windows.net", "usage", credential=_credential())
    pk, rk = time.strftime("%Y-%m-%d", time.gmtime()), pid(uid) or "anonymous"
    for _ in range(4):
        try:
            e = t.get_entity(pk, rk)
            e["questions"] = int(e.get("questions", 0)) + 1
            t.update_entity(e, etag=e.metadata["etag"], match_condition=MatchConditions.IfNotModified)
            return e["questions"]
        except Exception as ex:  # noqa: BLE001
            if "ResourceNotFound" in type(ex).__name__ + str(ex):
                try:
                    t.create_entity({"PartitionKey": pk, "RowKey": rk, "questions": 1})
                    return 1
                except Exception:  # noqa: BLE001
                    continue
    logging.warning("usage counter update failed")
    return 0


def _json(body: dict, status: int = 200) -> func.HttpResponse:
    return func.HttpResponse(json.dumps(body, default=str), status_code=status, mimetype="application/json",
                             headers={"Cache-Control": "no-store"})


@app.route(route="analyst", methods=["GET"])
def analyst(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse(PAGE, mimetype="text/html", headers={"Cache-Control": "no-store", "Content-Security-Policy": CSP,
                                                                 "X-Content-Type-Options": "nosniff"})


@app.route(route="api/health", methods=["GET"])
def health(req: func.HttpRequest) -> func.HttpResponse:
    return _json({"ok": True})


@app.route(route="api/ask", methods=["POST"])
def ask(req: func.HttpRequest) -> func.HttpResponse:
    t0 = time.time()
    uid = req.headers.get("x-ms-client-principal-id")
    try:
        body = req.get_json()
    except ValueError:
        return _json({"error": "send JSON: {\"question\": \"...\"}"}, 400)
    q = " ".join(str(body.get("question") or "").split())
    if not q:
        return _json({"error": "empty question"}, 400)
    if len(q) > MAX_Q:
        return _json({"error": f"questions are limited to {MAX_Q} characters"}, 400)
    if "history" in body:
        logging.warning("ASK_IGNORED_HISTORY %s", pid(uid))   # old page or a forged-history attempt
    if _count_question(uid) > DAILY:
        return _json({"error": f"daily limit reached ({DAILY} questions per person per day)"}, 429)
    from agent import ask as agent_ask
    store, user = _conversations(), pid(uid)
    cid, history = conversation.load(store, user, body.get("conversation"))
    try:
        r = agent_ask(q, history=history, conn=_conn(), verbose=False)
    except Exception as e:  # noqa: BLE001
        logging.exception("ask failed")
        return _json({"error": f"the analyst couldn't answer right now ({type(e).__name__}); try again in a minute"}, 502)
    if r["status"] == "completed":
        try:
            conversation.save(store, user, cid, history, q, r["answer"])
        except Exception:  # noqa: BLE001 - the answer still goes out; the next question starts fresh
            logging.exception("conversation save failed")
    r["conversation"] = cid
    r["seconds"] = round(time.time() - t0, 2)
    logging.warning("ASK_EVENT %s", json.dumps({
        "user": pid(uid), "seconds": r["seconds"], "status": r["status"], "usd": r["usd"],
        "tools": [c["tool"] for c in r["tool_calls"]],
        "unverified_quotes": sum(1 for x in r["quotes"] if not x["verified"]),
        "untraced_figures": sum(1 for x in r["figures"] if not x["verified"])}))
    return _json(r)
