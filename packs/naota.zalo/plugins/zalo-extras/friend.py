"""Friend tools of the `zalo-extras` plugin (naota.zalo store pack), for a personal Zalo account.

These are capabilities, not automation. Whom to befriend is decided by the model or asked for by the user; there is
no hook here that accepts every request or befriends whoever joins a group. How far a tool may go is governed by
Naota's normal permission levels:

    readonly  zalo_find_user, zalo_find_phones, zalo_search_friends, zalo_friend_status,
              zalo_friend_requests, zalo_sent_friend_requests, zalo_friend_aliases
    safe      zalo_set_friend_alias, zalo_remove_friend_alias
              (a nickname is visible to this account only, the other person is not told, and removing it restores
              the Zalo name, so nothing leaves the account)
    full      zalo_add_friend, zalo_accept_friend, zalo_reject_friend, zalo_undo_friend_request
              (the other person sees the action under the owner's name right away, like zalo_send_message)

Like the group tools, every call goes through `zalo_cli.run_cli` in the session folder of the connection the owner
already scanned, using the `friend ...` subcommands of the `naota-zalo` CLI. Zalo does not allow searching strangers
by name, only by phone number or username; names can be searched among existing friends.

Approving people who ask to join a GROUP is not here: the standard Zalo MCP already offers `zalo_list_join_requests`
and `zalo_review_join_requests`.
"""
from __future__ import annotations

import json
import re
from typing import Any, Iterable, List, Optional, Tuple

import zalo_cli

NOTE_LIMIT = 150         # message attached to a friend request; Zalo shows one short line
NICKNAME_LIMIT = 60      # a nickname replaces the Zalo name in the chat list, so keep it short
LIST_CAP = 50            # people returned per call: enough to choose from, not the whole address book
PHONE_BATCH = 20         # numbers per lookup; denser bulk lookups look like contact scraping to Zalo
ALIAS_PAGE = 100         # rows per `friend alias-list` page

_ZALO_ID = re.compile(r"^\d{4,25}$")
_PHONE = re.compile(r"^\+?\d[\d .-]{6,18}\d$")
_HANDLE = re.compile(r"^@?[A-Za-z0-9._-]{3,40}$")
_PHONE_NOISE = re.compile(r"[ .-]")
_LIST_SPLIT = re.compile(r"[,;\n]+")
_NOTHING_SENT_MARKS = ("No sent friend requests", "(112)")   # Zalo code 112: nothing pending


# ---- shared helpers ----------------------------------------------------------------------------------------------
def _account(args: dict) -> Tuple[Optional[dict], str]:
    """The connected Zalo account to use, or an "ERROR: ..." line."""
    blocker = zalo_cli.check()
    if blocker:
        return None, "ERROR: " + blocker
    conn, why = zalo_cli.pick_connection(zalo_cli.connections(), str(args.get("connection_id") or ""))
    if conn is None:
        return None, "ERROR: " + why
    return conn, ""


def _target_id(args: dict) -> Tuple[str, str]:
    """A well-formed `user_id`, or an error saying where to get one."""
    uid = _arg(args or {}, "user_id")
    if not uid:
        return "", ("ERROR: chưa có user_id (id Zalo của người đó). Lấy bằng zalo_find_user (số điện thoại hoặc "
                    "username) hoặc zalo_group_members (thành viên trong một nhóm).")
    if not _ZALO_ID.match(uid):
        return "", f"ERROR: user_id '{uid}' không phải id Zalo (id là một dãy số). Tìm id bằng zalo_find_user."
    return uid, ""


def _arg(args: dict, key: str) -> str:
    return str(args.get(key) or "").strip()


def _digits_only(text: str) -> str:
    return _PHONE_NOISE.sub("", text)


def _clip(data: Any, limit: int = 600) -> Any:
    try:
        dumped = json.dumps(data, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(data)[:limit]
    return data if len(dumped) <= limit else dumped[:limit] + "..."


def _went_through(ok: bool, err: str) -> bool:
    """Did an action succeed?

    `zalo_cli.interpret` wants JSON on stdout, but zca-js may resolve friend actions with `undefined`; the CLI then
    prints the word "undefined" instead of JSON although the action is done, and logs a "✓" line on stderr. A "✓"
    without any "✗" counts as done, otherwise the model would be told it failed and send the request again."""
    if ok:
        return True
    said = str(err or "")
    return "✓" in said and "✗" not in said


def _reply(**fields) -> str:
    return json.dumps({"ok": True, **fields}, ensure_ascii=False)


def _action_failed(action: str, err: str) -> str:
    """A timeout leaves the outcome unknown (the CLI may have finished first): say to check before retrying."""
    if zalo_cli.is_timeout(err):
        return (f"ERROR: {action} bị quá giờ, KHÔNG rõ đã xong hay chưa ({err}). Kiểm lại bằng zalo_friend_status "
                "rồi mới thử tiếp.")
    return f"ERROR: {action} không thành. {err}"


def _found_profile(data: Any) -> dict:
    """uid, name and avatar from `friend find` / `find-username`; zca-js returns them flat or wrapped in `data`."""
    record = data if isinstance(data, dict) else {}
    if not record.get("uid") and isinstance(record.get("data"), dict):
        record = record["data"]
    name = record.get("display_name") or record.get("displayName") or record.get("zalo_name") or record.get("zaloName")
    return {"uid": str(record.get("uid") or record.get("userId") or ""),
            "name": str(name or ""),
            "avatar": str(record.get("avatar") or "")}


def _person(record: Any) -> dict:
    """One row of a friend or request list -> {user_id, name}. Field names differ between zca-js calls."""
    record = record if isinstance(record, dict) else {}
    uid = record.get("userId") or record.get("uid") or record.get("user_id")
    name = record.get("displayName") or record.get("display_name") or record.get("zaloName") or record.get("zalo_name")
    return {"user_id": str(uid or ""), "name": str(name or "")}


def _capped(rows: List[dict], key: str, **extra) -> dict:
    """Common shape of the list answers: count of everything, the first LIST_CAP rows, and whether we cut."""
    return {"count": len(rows), key: rows[:LIST_CAP], "truncated": len(rows) > LIST_CAP, **extra}


async def _simple_action(args: dict, command: List[str], action: str) -> str:
    """accept / reject / undo / remove nickname: one user id in, `{account, user_id, result}` out."""
    args = args or {}
    conn, problem = _account(args)
    if conn is None:
        return problem
    uid, problem = _target_id(args)
    if not uid:
        return problem
    ok, data, err = await zalo_cli.run_cli(conn, command, [uid])
    if not _went_through(ok, err):
        return _action_failed(action, err)
    return _reply(account=conn["label"], user_id=uid, result=_clip(data))


# ---- readers -----------------------------------------------------------------------------------------------------
async def find_user(args, ctx):
    args = args or {}
    conn, problem = _account(args)
    if conn is None:
        return problem
    query = _arg(args, "query")
    if not query:
        return "ERROR: chưa có query (số điện thoại, id Zalo hoặc username Zalo)."
    digits = _digits_only(query)
    if _PHONE.match(query) or _ZALO_ID.match(digits):
        ok, data, err = await zalo_cli.run_cli(conn, ["friend", "find"], [digits])
    elif _HANDLE.match(query):
        ok, data, err = await zalo_cli.run_cli(conn, ["friend", "find-username"], [query.lstrip("@")])
    else:
        return ("ERROR: query phải là số điện thoại, id Zalo (dãy số) hoặc username Zalo. Muốn tìm theo TÊN thì dùng "
                "zalo_group_members (trong một nhóm) hoặc zalo_search_threads (người từng nhắn).")
    if not ok:
        return f"ERROR: không tìm thấy được người dùng Zalo '{query}'. {err}"
    found = _found_profile(data)
    if not found["uid"]:
        return f"ERROR: không có người dùng Zalo nào khớp '{query}' (có thể họ đã tắt tìm bằng số điện thoại)."
    return _reply(account=conn["label"], query=query, user_id=found["uid"], name=found["name"], avatar=found["avatar"])


async def friend_status(args, ctx):
    args = args or {}
    conn, problem = _account(args)
    if conn is None:
        return problem
    uid, problem = _target_id(args)
    if not uid:
        return problem
    ok, data, err = await zalo_cli.run_cli(conn, ["friend", "request-status"], [uid])
    if not ok:
        return f"ERROR: không xem được tình trạng kết bạn với {uid}. {err}"
    state = data if isinstance(data, dict) else {}
    # Zalo's naming: is_requested = WE already asked them; is_requesting = THEY are asking us.
    return _reply(account=conn["label"], user_id=uid,
                  is_friend=bool(state.get("is_friend")),
                  i_sent_request=bool(state.get("is_requested")),
                  they_sent_request=bool(state.get("is_requesting")),
                  raw=_clip(state))


async def search_friends(args, ctx):
    args = args or {}
    conn, problem = _account(args)
    if conn is None:
        return problem
    name = _arg(args, "name")
    if len(name) < 2:
        return "ERROR: chưa có name (cần ít nhất 2 ký tự của tên bạn bè muốn tìm)."
    ok, data, err = await zalo_cli.run_cli(conn, ["friend", "search"], [name])
    if not ok:
        return f"ERROR: chưa dò được danh sách bạn bè. {err}"
    rows = [p for p in (_person(x) for x in (data if isinstance(data, list) else [])) if p["user_id"]]
    hint = "" if rows else ("Không có bạn bè nào tên như vậy. Người chưa kết bạn thì tìm bằng zalo_find_user "
                            "(số điện thoại hoặc username).")
    return _reply(account=conn["label"], name=name, **_capped(rows, "friends"), note=hint)


async def incoming_requests(args, ctx):
    args = args or {}
    conn, problem = _account(args)
    if conn is None:
        return problem
    ok, data, err = await zalo_cli.run_cli(conn, ["friend", "recommendations"], [])
    if not ok:
        return f"ERROR: không đọc được các lời mời kết bạn. {err}"
    entries = data.get("recommItems") if isinstance(data, dict) else None
    rows = []
    for entry in entries or []:
        info = (entry or {}).get("dataInfo") or {}
        # recommType 2 is a real request sent to us; other types are Zalo's "people you may know".
        if info.get("recommType") != 2:
            continue
        row = _person(info)
        if row["user_id"]:
            row["message"] = str((info.get("recommInfo") or {}).get("message") or "")
            rows.append(row)
    return _reply(account=conn["label"], **_capped(rows, "requests"))


async def sent_requests(args, ctx):
    args = args or {}
    conn, problem = _account(args)
    if conn is None:
        return problem
    ok, data, err = await zalo_cli.run_cli(conn, ["friend", "sent-requests"], [])
    if not ok:
        # With nothing pending Zalo answers code 112 and the CLI prints a notice instead of JSON: an empty list.
        if any(mark in str(err) for mark in _NOTHING_SENT_MARKS):
            return _reply(account=conn["label"], count=0, requests=[])
        return f"ERROR: không đọc được các lời mời đã gửi. {err}"
    rows = []
    for key, value in (data.items() if isinstance(data, dict) else []):
        row = _person(value)
        row["user_id"] = row["user_id"] or str(key)   # zca-js keys the map by id and may not repeat it inside
        if _ZALO_ID.match(row["user_id"]):
            rows.append(row)
    return _reply(account=conn["label"], **_capped(rows, "requests"))


def _phone_inputs(raw: Any) -> Iterable[Any]:
    if isinstance(raw, str):
        return _LIST_SPLIT.split(raw)
    if isinstance(raw, (list, tuple)):
        return raw
    return []


async def find_phones(args, ctx):
    args = args or {}
    conn, problem = _account(args)
    if conn is None:
        return problem
    numbers: List[str] = []
    rejected: List[str] = []
    for item in _phone_inputs(args.get("phones")):
        text = str(item or "").strip()
        if not text:
            continue
        if _PHONE.match(text):
            numbers.append(_digits_only(text))
        else:
            rejected.append(text)
    numbers = list(dict.fromkeys(numbers))
    if rejected:
        return f"ERROR: mấy mục này không phải số điện thoại: {', '.join(rejected[:5])}."
    if not numbers:
        return "ERROR: chưa có phones (danh sách số điện thoại)."
    if len(numbers) > PHONE_BATCH:
        return (f"ERROR: mỗi lượt tra tối đa {PHONE_BATCH} số (tra dày quá Zalo có thể coi là quét danh bạ). "
                "Hãy chia ra nhiều lượt.")
    ok, data, err = await zalo_cli.run_cli(conn, ["friend", "find-phones"], numbers)
    if not ok:
        return f"ERROR: không tra được các số điện thoại này. {err}"
    found = []
    for phone, value in (data.items() if isinstance(data, dict) else []):
        row = _person(value)
        if row["user_id"]:
            found.append({"phone": str(phone), **row})
    # Zalo may answer 84xxxxxxxxx for a number asked as 0xxxxxxxxx, so compare the last nine digits.
    tails = {row["phone"][-9:] for row in found}
    return _reply(account=conn["label"], found=found, not_found=[n for n in numbers if n[-9:] not in tails])


async def list_aliases(args, ctx):
    args = args or {}
    conn, problem = _account(args)
    if conn is None:
        return problem
    try:
        page = max(1, int(args.get("page") or 1))
    except (TypeError, ValueError):
        page = 1
    ok, data, err = await zalo_cli.run_cli(conn, ["friend", "alias-list"], [], ["-c", str(ALIAS_PAGE), "-p", str(page)])
    if not ok:
        return f"ERROR: chưa lấy được các tên gợi nhớ. {err}"
    if isinstance(data, dict):
        entries = data.get("items")
    elif isinstance(data, list):
        entries = data
    else:
        entries = []
    rows = []
    for entry in entries or []:
        entry = entry if isinstance(entry, dict) else {}
        uid = str(entry.get("userId") or entry.get("uid") or "")
        if _ZALO_ID.match(uid):
            rows.append({"user_id": uid, "alias": str(entry.get("alias") or "")})
    more = "Mỗi trang có tối đa 100 người; còn nữa thì gọi lại với page tiếp theo." if len(rows) >= ALIAS_PAGE else ""
    return _reply(account=conn["label"], page=page, **_capped(rows, "aliases"), note=more)


# ---- actions -----------------------------------------------------------------------------------------------------
async def add_friend(args, ctx):
    args = args or {}
    conn, problem = _account(args)
    if conn is None:
        return problem
    uid, problem = _target_id(args)
    if not uid:
        return problem
    message = _arg(args, "message")
    if len(message) > NOTE_LIMIT:
        return f"ERROR: lời nhắn kèm lời mời vượt quá {NOTE_LIMIT} ký tự."
    ok, data, err = await zalo_cli.run_cli(conn, ["friend", "add"], [uid], ["-m", message] if message else [])
    if not _went_through(ok, err):
        return _action_failed("gửi lời mời kết bạn", err)
    return _reply(account=conn["label"], user_id=uid, message=message, result=_clip(data))


async def accept_friend(args, ctx):
    return await _simple_action(args, ["friend", "accept"], "nhận lời mời kết bạn")


async def reject_friend(args, ctx):
    return await _simple_action(args, ["friend", "reject"], "từ chối lời mời kết bạn")


async def undo_request(args, ctx):
    return await _simple_action(args, ["friend", "undo-request"], "rút lại lời mời kết bạn")


async def remove_alias(args, ctx):
    return await _simple_action(args, ["friend", "alias-remove"], "bỏ tên gợi nhớ")


async def set_alias(args, ctx):
    args = args or {}
    conn, problem = _account(args)
    if conn is None:
        return problem
    uid, problem = _target_id(args)
    if not uid:
        return problem
    nickname = " ".join(str(args.get("alias") or "").split())
    if not nickname:
        return "ERROR: chưa có alias (tên gợi nhớ muốn đặt). Muốn bỏ tên gợi nhớ thì dùng zalo_remove_friend_alias."
    if len(nickname) > NICKNAME_LIMIT:
        return f"ERROR: tên gợi nhớ vượt quá {NICKNAME_LIMIT} ký tự."
    # A nickname starting with "-" (say "-VIP-") is safe: run_cli puts "--" before positionals in that case.
    ok, data, err = await zalo_cli.run_cli(conn, ["friend", "alias"], [uid, nickname])
    if not _went_through(ok, err):
        return _action_failed("đặt tên gợi nhớ", err)
    return _reply(account=conn["label"], user_id=uid, alias=nickname, result=_clip(data),
                  note="Tên gợi nhớ chỉ tài khoản này nhìn thấy, người kia không nhận được thông báo nào.")


# ---- registration ------------------------------------------------------------------------------------------------
_ACCOUNT_FIELD = {"connection_id": {"type": "string",
                                    "description": "id kết nối Zalo; chỉ cần khi máy đấu nhiều tài khoản Zalo"}}
_PERSON_FIELD = {"user_id": {"type": "string", "description": "id Zalo của người đó (một dãy số)"}}


def _obj(properties: dict, required: Optional[List[str]] = None) -> dict:
    schema = {"type": "object", "properties": {**properties, **_ACCOUNT_FIELD}}
    if required:
        schema["required"] = required
    return schema


def _tool_table() -> tuple:
    """Built fresh on every register() call, so no two registrations share one schema object."""
    return (
        dict(name="zalo_find_user", handler=find_user, min_mode="readonly",
             description=("Tìm một người dùng Zalo bằng số điện thoại, id Zalo hoặc username, trả về user_id và tên hiển "
                          "thị. Chỉ đọc. Muốn tìm theo tên trong một nhóm thì dùng zalo_group_members."),
             schema=_obj({"query": {"type": "string", "description": "số điện thoại, id Zalo hoặc username Zalo"}},
                         ["query"])),
        dict(name="zalo_friend_status", handler=friend_status, min_mode="readonly",
             description=("Xem tình trạng kết bạn giữa tài khoản Zalo đã kết nối và một người: đã là bạn chưa, mình đã gửi "
                          "lời mời chưa, họ có đang mời mình không. Chỉ đọc."),
             schema=_obj(dict(_PERSON_FIELD), ["user_id"])),
        dict(name="zalo_search_friends", handler=search_friends, min_mode="readonly",
             description=("Tìm theo TÊN trong danh sách bạn bè của tài khoản Zalo đã kết nối, trả về user_id (dùng làm "
                          "threadId để nhắn tin) và tên. Chỉ đọc. Người chưa là bạn thì dùng zalo_find_user."),
             schema=_obj({"name": {"type": "string", "description": "một phần tên hiển thị hoặc tên Zalo"}}, ["name"])),
        dict(name="zalo_friend_requests", handler=incoming_requests, min_mode="readonly",
             description=("Các lời mời kết bạn người khác gửi tới tài khoản Zalo đã kết nối và đang chờ duyệt (user_id, "
                          "tên, lời nhắn). Chỉ đọc. Nhận hoặc từ chối bằng zalo_accept_friend / zalo_reject_friend."),
             schema=_obj({})),
        dict(name="zalo_sent_friend_requests", handler=sent_requests, min_mode="readonly",
             description=("Các lời mời kết bạn tài khoản Zalo đã kết nối đã gửi đi mà người kia chưa nhận. Chỉ đọc. Rút "
                          "lại bằng zalo_undo_friend_request."),
             schema=_obj({})),
        dict(name="zalo_find_phones", handler=find_phones, min_mode="readonly",
             description=("Tra cùng lúc nhiều số điện thoại (tối đa 20): số nào có Zalo thì kèm user_id và tên, số nào "
                          "không tìm thấy. Chỉ đọc."),
             schema=_obj({"phones": {"type": "array", "items": {"type": "string"}, "description": "các số điện thoại"}},
                         ["phones"])),
        dict(name="zalo_add_friend", handler=add_friend, min_mode="full",
             description=("Gửi lời mời kết bạn Zalo tới một người bằng tài khoản Zalo đã kết nối. Tham số: user_id, "
                          "message (lời nhắn kèm theo, tuỳ chọn, tối đa 150 ký tự)."),
             schema=_obj({**_PERSON_FIELD, "message": {"type": "string", "description": "lời nhắn kèm lời mời (tuỳ chọn)"}},
                         ["user_id"])),
        dict(name="zalo_accept_friend", handler=accept_friend, min_mode="full",
             description="Đồng ý lời mời kết bạn Zalo mà một người đã gửi tới tài khoản Zalo đã kết nối. Tham số: user_id.",
             schema=_obj(dict(_PERSON_FIELD), ["user_id"])),
        dict(name="zalo_reject_friend", handler=reject_friend, min_mode="full",
             description="Không nhận lời mời kết bạn Zalo mà một người gửi tới tài khoản Zalo đã kết nối. Tham số: user_id.",
             schema=_obj(dict(_PERSON_FIELD), ["user_id"])),
        dict(name="zalo_friend_aliases", handler=list_aliases, min_mode="readonly",
             description=("Danh sách tên gợi nhớ (alias) mà tài khoản Zalo đã kết nối đặt cho bạn bè: user_id và tên gợi "
                          "nhớ, mỗi trang 100 người (tham số page). Chỉ đọc."),
             schema=_obj({"page": {"type": "integer", "description": "số trang, bắt đầu từ 1"}})),
        dict(name="zalo_set_friend_alias", handler=set_alias, min_mode="safe",
             description=("Đổi tên một khách hay bạn bè trên tài khoản Zalo đã kết nối bằng tên gợi nhớ (alias). Tên này "
                          "hiện thay tên Zalo của họ, chỉ tài khoản này thấy, người kia không được báo. Tham số: user_id "
                          "(lấy bằng zalo_search_friends hoặc zalo_find_user), alias (tối đa 60 ký tự)."),
             schema=_obj({**_PERSON_FIELD, "alias": {"type": "string", "description": "tên gợi nhớ muốn đặt"}},
                         ["user_id", "alias"])),
        dict(name="zalo_remove_friend_alias", handler=remove_alias, min_mode="safe",
             description=("Bỏ tên gợi nhớ (alias) đã đặt cho một người trên tài khoản Zalo đã kết nối, để hiện lại tên "
                          "Zalo gốc của họ. Tham số: user_id."),
             schema=_obj(dict(_PERSON_FIELD), ["user_id"])),
        dict(name="zalo_undo_friend_request", handler=undo_request, min_mode="full",
             description="Thu hồi lời mời kết bạn mà tài khoản Zalo đã kết nối gửi cho một người trước đó. Tham số: user_id.",
             schema=_obj(dict(_PERSON_FIELD), ["user_id"])),
    )


def register(ctx):
    for spec in _tool_table():
        ctx.register_tool(check_fn=zalo_cli.check, **spec)
