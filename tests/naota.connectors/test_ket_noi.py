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
        "pancake-chat": (["pancake-chat-mcp-1.1.0.tgz", "pancake-chat-mcp-1.1.1.tgz"], ["pancake-chat-mcp"]),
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
        risk = template("tts-dropship")["risk"]
        for words in ("CHATBOT TRẢ LỜI KHÁCH", "ĐƠN THẬT", "KHÔNG phải bạn"):
            self.assertIn(words, risk)
        card = (STORE / "packs/naota.tts-dropship/naota-pack.yaml").read_text(encoding="utf-8")
        self.assertIn("chatbot trả lời khách cũng tạo được đơn thật", card)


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
                self.assertEqual(mcp_catalog.classify(con, tool), level, tool)


if __name__ == "__main__":
    unittest.main()
