"""Connector templates against NAOTA's own code: old connections move on, tool levels are safe.

    NAOTA_OS_DIR=/path/to/naota python tests/naota.connectors/test_ket_noi.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

STORE = Path(__file__).resolve().parents[2]
SERVER = Path(os.environ.get("NAOTA_OS_DIR") or STORE.parent / "naota").resolve() / "server"
sys.path.insert(0, str(SERVER))
os.environ["NAOTA_STATE_DIR"] = tempfile.mkdtemp(prefix="naota-ket-noi-")

import mcp_catalog  # noqa: E402
import mcp_store  # noqa: E402

MCP = "https://raw.githubusercontent.com/vuongtex/naota-store/main/mcp/"


def template(name):
    return json.loads((STORE / "packs" / f"naota.{name}" / "connectors" / f"{name}.json").read_text(encoding="utf-8"))


class OldConnections(unittest.TestCase):
    """A saved connection keeps its command, so every address ever shipped must lead to the new one."""

    SHIPPED = {
        "nhanh": (["nhanh-mcp-1.0.0-aa47d76.tgz", "nhanh-mcp-2.0.0.tgz", "nhanh-mcp-2.0.1.tgz"],
                  ["nhanh-mcp"]),
        "pancake-chat": (["pancake-chat-mcp-1.1.0.tgz", "pancake-chat-mcp-1.1.1.tgz",
                          "pancake-chat-mcp-1.1.2.tgz"], ["pancake-chat-mcp"]),
        "kiotviet": (["kiotviet-mcp-0.1.0-ba00e4a.tgz"], ["kiotviet-mcp", "mcp"]),
    }

    def test_every_shipped_address_moves_to_the_current_server(self):
        for name, (files, tail) in self.SHIPPED.items():
            con = template(name)
            for file in files:
                saved = {"command": "npx", "args": ["-y", "--package=" + MCP + file, *tail]}
                self.assertEqual(mcp_store._launch_command(saved, con), (con["command"], con["args"]), file)
                self.assertTrue((STORE / "mcp" / file).is_file(), f"{file} still serves packs not updated yet")
            edited = {"command": "npx", "args": ["-y", "--package=/home/me/own.tgz", *tail]}
            self.assertEqual(mcp_store._launch_command(edited, con)[1], edited["args"], "an edited command stays")


class Pinned(unittest.TestCase):
    def test_hostinger_runs_one_reviewed_release(self):
        con = template("hostinger")
        self.assertRegex(con["args"][-1], r"^hostinger-api-mcp@\d+\.\d+\.\d+$")
        for old in ("hostinger-api-mcp", "hostinger-api-mcp@latest"):
            self.assertEqual(mcp_store._launch_command({"command": "npx", "args": ["-y", old]}, con)[1], con["args"])


class ConsentText(unittest.TestCase):
    def test_tts_says_a_customer_chatbot_can_place_real_orders(self):
        # Not fixed sentences: both texts must tell the owner who approves, and that it is for real.
        risk = template("tts-dropship")["risk"].casefold()
        for words in ("chatbot trả lời khách", "là khách, không phải bạn", "lên đơn thật"):
            self.assertIn(words, risk)
        card = (STORE / "packs/naota.tts-dropship/naota-pack.yaml").read_text(encoding="utf-8").casefold()
        for words in ("chatbot", "đơn thật", "không hỏi lại chủ"):
            self.assertIn(words, card)


RANK = {"read": 0, "write": 1, "danger": 2}


def holds(got: str, wanted: str) -> bool:
    """A read stays a read. Anything heavier may be raised by the app (it does so by name), never lowered."""
    return got == "read" if wanted == "read" else RANK[got] >= RANK[wanted]


class EveryConnector(unittest.TestCase):
    """muc-quyen.json: tool names read from each vendor's own source or documents, with their level."""

    @classmethod
    def setUpClass(cls):
        cls.all = {p.stem: json.loads(p.read_text(encoding="utf-8"))
                   for p in (STORE / "packs").glob("*/connectors/*.json")}
        cls.levels = json.loads((Path(__file__).parent / "muc-quyen.json").read_text(encoding="utf-8"))

    def test_known_tools_have_their_level(self):
        self.assertGreater(sum(map(len, self.levels.values())), 450)
        for name, tools in self.levels.items():
            got = {tool: mcp_catalog.classify(self.all[name], tool) for tool in tools}
            wrong = {t: (got[t], tools[t]) for t in tools if not holds(got[t], tools[t])}
            self.assertFalse(wrong, name)

    def test_a_tool_nobody_listed_is_never_a_read(self):
        for name, con in self.all.items():
            for tool in ("brand_new_tool", "send_thing", "reply_to_all", "forwardMail", "trash_it", "delete_all",
                         "pay_invoice", "publish_now", "call_anything", "run_code", "mark_as_seen"):
                self.assertNotEqual(mcp_catalog.classify(con, tool), "read", f"{name}: {tool}")

    def test_sending_mail_needs_full_access(self):
        for level, mode in (("readonly", "full"), ("safe", "full"), ("full", "auto")):
            for tool in ("send_message", "reply", "forward", "trash_thread", "create_filter"):
                self.assertFalse(mcp_catalog.allowed(self.all["gmail"], level, mode, tool, {})[0], (level, mode, tool))
        self.assertTrue(mcp_catalog.allowed(self.all["gmail"], "safe", "full", "create_draft", {})[0])


class PancakePos(unittest.TestCase):
    def test_orders_and_money_are_refused_at_draft_with_the_way_out(self):
        con = template("pancake-pos")
        for tool, action in (("pos_order_write", "create"), ("pos_transaction_write", "create"), ("pos_auto_voice", "call"),
                             ("pos_voucher_write", "create_many"), ("pos_webhook", "update")):
            ok, why = mcp_catalog.allowed(con, "safe", "full", tool, {"action": action})
            self.assertFalse(ok, tool)
            self.assertIn("trang Kết nối", why)
            self.assertTrue(mcp_catalog.allowed(con, "full", "full", tool, {"action": action})[0])
        self.assertTrue(mcp_catalog.allowed(con, "safe", "full", "pos_product_write", {"action": "update"})[0])
        for tool, action in (("pos_order", "list"), ("pos_customer", "get"), ("pos_transaction", "list")):
            self.assertTrue(mcp_catalog.allowed(con, "readonly", "full", tool, {"action": action})[0], tool)
        self.assertIn("Sửa quyền", con["risk"])


class XLevels(unittest.TestCase):
    def test_only_reads_are_reads(self):
        con = template("x-twitter")
        want = {
            "danger": ["deleteLists", "deletePosts", "deleteUsersBookmark", "removeListsMemberByUserId", "createPosts",
                       "repostPost", "blockUsersDms", "muteUser", "createDirectMessagesByConversationId",
                       "delete_post_by_id", "sendChatMessage"],
            "write": ["createLists", "updateLists", "addListsMember", "followList", "likePost", "unfollowUser",
                      "createUsersBookmark", "spreadThread", "someNewTool"],
            "read": ["getListsById", "getUsersByUsername", "searchPostsRecent", "getPostsCountsRecent",
                     "findTweetById", "list_members", "getUsersTimeline"],
        }
        for level, tools in want.items():
            for tool in tools:
                self.assertTrue(holds(mcp_catalog.classify(con, tool), level), tool)


if __name__ == "__main__":
    unittest.main()
