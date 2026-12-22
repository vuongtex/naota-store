"""Tests of the Naota Gate pack.

    NAOTA_OS_DIR=<NAOTA checkout> python tests/naota.gate/test_naota_gate.py

The plugin is mounted on a tiny web app of its own. From NAOTA come only the real `config` and
`web_security` modules; the tool hub is replaced by a recorder. No network, no real settings.
"""
import base64
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

sys.dont_write_bytecode = True
if not os.environ.get("NAOTA_OS_DIR"):
    raise SystemExit("set NAOTA_OS_DIR to a NAOTA checkout")
sys.path.insert(0, str(Path(os.environ["NAOTA_OS_DIR"]) / "server"))
_state = tempfile.TemporaryDirectory(prefix="gate-test-", ignore_cleanup_errors=True)
os.environ["NAOTA_STATE_DIR"] = _state.name

from starlette.applications import Starlette  # noqa: E402
from starlette.responses import JSONResponse  # noqa: E402
from starlette.routing import Route  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

import config  # noqa: E402

PLUGIN = Path(__file__).resolve().parents[2] / "packs/naota.gate/plugins/naota-gate"
SHOP = "https://hangtra.example"
GATE = "/ext/naota-gate"
TO_CLAUDE = "https://claude.ai/api/mcp/auth_callback"

hub_calls = []


async def _hub(request, level, **options):
    hub_calls.append({"level": level, **options})
    return JSONResponse({"jsonrpc": "2.0", "id": 1, "result": {}})


sys.modules["mcp_hub"] = types.SimpleNamespace(tra_loi_jsonrpc=_hub)


class Context:
    """The part of the core's plugin context this pack uses."""
    slug = "naota-gate"

    def __init__(self, folder):
        self.data_dir = Path(folder)
        self.routes, self.private = [], set()

    def _add(self, path, handler, methods, strip_cookies):
        import inspect

        async def run(request):
            if strip_cookies:
                request.scope["headers"] = [h for h in request.scope["headers"] if h[0] != b"cookie"]
            answer = handler(request, self)
            return await answer if inspect.isawaitable(answer) else answer
        self.routes.append(Route(path, run, methods=list(methods)))

    def register_http(self, path, handler, methods=("GET",), public=False, no_cookie=False):
        if not public:
            self.private |= {(path, m) for m in methods}
        for slug in ("naota-gate", "naota-trong-chatgpt"):
            self._add(f"/ext/{slug}/{path}", handler, methods, no_cookie)

    def register_well_known(self, name, handler):
        for tail in ("", "/{rest:path}"):
            self._add(f"/.well-known/{name}{tail}", handler, ("GET",), True)


def load(folder):
    import importlib.util
    spec = importlib.util.spec_from_file_location("gate_under_test", PLUGIN / "plugin.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    context = Context(folder)
    module.register(context)
    return context


def part(name):
    return sys.modules[f"naota_gate_parts.{name}"]


def pair():
    secret = base64.urlsafe_b64encode(os.urandom(40)).decode().rstrip("=")
    return secret, base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()).decode().rstrip("=")


class GateCase(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory(prefix="gate-", ignore_cleanup_errors=True)
        self.addCleanup(self.box.cleanup)
        self.context = load(self.box.name)
        self.settings = {"domain": {"custom": "hangtra.example"}}
        self.password = True
        for name, stand_in in (("read_settings", lambda: self.settings), ("auth_enabled", lambda *_: self.password),
                               ("valid_session", lambda cookie: cookie in ("chu", "chu-may-2"))):
            patch = mock.patch.object(config, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        app = Starlette(routes=self.context.routes)
        self.anyone = TestClient(app, base_url="http://inside:7777")
        self.owner = TestClient(app, base_url="http://inside:7777", cookies={"naota_session": "chu"})
        hub_calls.clear()

    def register(self, name="Claude", uris=(TO_CLAUDE,)):
        return self.anyone.post(f"{GATE}/oauth/register", json={"client_name": name, "redirect_uris": list(uris)})

    def knock(self, who, app, challenge, back=TO_CLAUDE, **more):
        asked = {"response_type": "code", "client_id": app, "redirect_uri": back, "state": "bàn 7",
                 "code_challenge": challenge, "code_challenge_method": "S256", **more}
        return who.get(f"{GATE}/oauth/authorize", params=asked, follow_redirects=False)

    def answer(self, page, choice="dong_y", who=None, **headers):
        ticket = re.search(r'name="yeu_cau" value="([^"]+)"', page.text)[1]
        return (who or self.owner).post(f"{GATE}/oauth/authorize", data={"yeu_cau": ticket, "tra_loi": choice},
                                        headers=headers, follow_redirects=False)

    def code(self, app, challenge, back=TO_CLAUDE):
        sent_to = self.answer(self.knock(self.owner, app, challenge, back)).headers["location"]
        return parse_qs(urlsplit(sent_to).query)["code"][0]

    def token(self, **fields):
        return self.anyone.post(f"{GATE}/oauth/token", data=fields)

    def trade(self, app, code, secret, back=TO_CLAUDE):
        return self.token(grant_type="authorization_code", client_id=app, code=code, code_verifier=secret,
                          redirect_uri=back)

    def connected(self, name="Claude"):
        app = self.register(name).json()["client_id"]
        secret, challenge = pair()
        return app, self.trade(app, self.code(app, challenge), secret).json()

    def call(self, access, path=GATE):
        return self.anyone.post(f"{path}/mcp", json={}, headers={"Authorization": f"Bearer {access}"})

    def book(self):
        return json.loads((Path(self.box.name) / "kho.json").read_text("utf-8"))


class Strangers(GateCase):
    def test_visits_leave_nothing_on_disk(self):
        app = self.register("Nguoi la").json()["client_id"]
        for _ in range(5):
            self.register()
            page = self.knock(self.anyone, app, pair()[1])
            self.assertIn('name="password"', page.text)
            self.assertNotIn("yeu_cau", page.text)
        self.assertEqual([p.name for p in Path(self.box.name).iterdir()], ["khoa.json"])

    def test_an_altered_client_id_is_worthless(self):
        app = self.register().json()["client_id"]
        mark, body, seal = app.split(".")
        for fake in (f"{mark}.{body[:-2]}AA.{seal}", f"{mark}.{body}.{seal[:-3]}", f"{mark}.{body}", f"{mark}..", "é.é.é"):
            self.assertEqual(self.knock(self.owner, fake, pair()[1]).status_code, 400, fake)

    def test_registration_limits(self):
        for uris in ([TO_CLAUDE] * 11, ["https://claude.ai/" + "d" * 1200], [f"https://claude.ai/{i}" + "d" * 600 for i in range(6)]):
            self.assertEqual(self.register(uris=uris).json()["error"], "invalid_redirect_uri")
        huge = self.anyone.post(f"{GATE}/oauth/register", content=b" " * 70_000 + b"{}")
        self.assertEqual(huge.status_code, 400)

    def test_deceptive_name_is_cleaned_and_escaped(self):
        app = self.register('Cl\u202eaude\n<b onclick="x">' + "z" * 200).json()
        self.assertLessEqual(len(app["client_name"]), 80)
        page = self.knock(self.owner, app["client_id"], pair()[1]).text
        self.assertNotIn("\u202e", page)
        self.assertNotIn("<b onclick", page)


class RedirectAddresses(GateCase):
    def test_only_trusted_places(self):
        allowed = part("addresses").parse_back
        for uri in (TO_CLAUDE, "https://CLAUDE.ai/x", "https://a.b.openai.com/", "http://[::1]/x", "http://localhost"):
            self.assertTrue(allowed(uri), uri)
        for uri in ("https://claude.ai\\@ke-gian.example/", "https://claude.ai%2eke-gian.example/", "https://openai.com/x",
                    "https://claude.ai./x", "https://claude.ai/x#y", "https://claude.ai/ x", "https://claude.ai/x\r\nSet-Cookie:a",
                    "https://claude.ai\u3002ke-gian.example", "https://\u212a.claude.ai/", "http://localhost:99999/",
                    "http://localhost:/", "//claude.ai/x", "http://[::1]ke-gian.example/", "http://0.0.0.0/", None, 7):
            self.assertIsNone(allowed(uri), uri)

    def test_port_is_free_only_on_this_computer(self):
        known = part("addresses").registered
        self.assertTrue(known("http://localhost:5/cb?a=1", ["http://localhost/cb?a=1"]))
        self.assertIsNone(known("http://localhost:5/cb?a=2", ["http://localhost/cb?a=1"]))
        self.assertIsNone(known("http://127.0.0.1:5/cb", ["http://localhost:5/cb"]))
        self.assertIsNone(known("https://localhost:5/cb", ["http://localhost:5/cb"]))
        self.assertIsNone(known("https://claude.ai:8443/cb", ["https://claude.ai/cb"]))
        self.assertIsNone(known("https://xau.example/", ["https://xau.example/"]), "an old row must not widen the rule")


class Consent(GateCase):
    def test_ticket_belongs_to_the_browser_that_opened_it(self):
        app = self.register().json()["client_id"]
        page = self.knock(self.owner, app, pair()[1])
        self.owner.cookies.set("naota_session", "chu-may-2")
        self.assertEqual(self.answer(page).status_code, 400)
        self.owner.cookies.set("naota_session", "chu")
        self.assertEqual(self.answer(page).status_code, 302)

    def test_no_session_or_another_site_cannot_answer(self):
        self.assertIn(("oauth/authorize", "POST"), self.context.private)
        page = self.knock(self.owner, self.register().json()["client_id"], pair()[1])
        self.assertEqual(self.answer(page, who=self.anyone).status_code, 403)
        self.assertEqual(self.answer(page, **{"Sec-Fetch-Site": "same-site"}).status_code, 403)
        for path in ("cai-dat", "ngat"):
            self.assertIn((path, "POST"), self.context.private)
            self.assertEqual(self.owner.post(f"{GATE}/{path}", headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)

    def test_a_vague_answer_is_a_no(self):
        page = self.knock(self.owner, self.register().json()["client_id"], pair()[1])
        self.assertNotIn("location", self.answer(page, "gi-do").headers)
        self.assertEqual(self.book()["ma"], {})

    def test_state_comes_back_untouched_and_app_is_remembered_only_after_yes(self):
        app = self.register().json()["client_id"]
        page = self.knock(self.owner, app, pair()[1])
        self.assertEqual(self.book()["clients"], {})
        sent_to = self.answer(page).headers["location"]
        self.assertEqual(parse_qs(urlsplit(sent_to).query)["state"], ["bàn 7"])
        self.assertIn(app, self.book()["clients"])

    def test_page_guards(self):
        page = self.knock(self.owner, self.register().json()["client_id"], pair()[1])
        policy = page.headers["content-security-policy"]
        nonce = re.search(r"script-src 'nonce-([^']+)'", policy)[1]
        self.assertEqual(set(re.findall(r'<(?:script|style)([^>]*)>', page.text)), {f' nonce="{nonce}"'})
        self.assertEqual(page.headers["referrer-policy"], "same-origin")
        self.assertNotIn("form-action", policy)


class Tokens(GateCase):
    def test_one_code_two_hands(self):
        app = self.register().json()["client_id"]
        secret, challenge = pair()
        code, seen = self.code(app, challenge), []
        hands = [threading.Thread(target=lambda: seen.append(self.trade(app, code, secret).status_code)) for _ in range(6)]
        [h.start() for h in hands]
        [h.join() for h in hands]
        self.assertEqual(sorted(seen), [200] + [400] * 5)

    def test_simultaneous_renewals_do_not_lose_each_other(self):
        lines = [self.connected() for _ in range(6)]
        fresh = []

        def renew(app, tokens):
            fresh.append(self.token(grant_type="refresh_token", client_id=app, refresh_token=tokens["refresh_token"]).json())
        hands = [threading.Thread(target=renew, args=line) for line in lines]
        [h.start() for h in hands]
        [h.join() for h in hands]
        self.assertEqual([self.call(t["access_token"]).status_code for t in fresh], [200] * 6)

    def test_reloaded_plugin_shares_the_lock(self):
        before = part("store")
        load(self.box.name)
        self.assertIsNot(before, part("store"))
        self.assertIs(before.LOCK, part("store").LOCK)

    def test_spent_token_ends_the_connection_even_under_another_name(self):
        app, first = self.connected()
        second = self.token(grant_type="refresh_token", client_id=app, refresh_token=first["refresh_token"]).json()
        self.token(grant_type="refresh_token", client_id="ke-khac", refresh_token=first["refresh_token"])
        self.assertEqual(self.call(second["access_token"]).status_code, 401)

    def test_failed_attempts_do_not_write(self):
        self.connected()
        file = Path(self.box.name) / "kho.json"
        stamp = file.stat().st_mtime_ns
        self.trade("la", "la", "la")
        self.token(grant_type="refresh_token", client_id="la", refresh_token="la")
        self.anyone.post(f"{GATE}/oauth/revoke", data={"token": "la"})
        self.assertEqual(file.stat().st_mtime_ns, stamp)

    def test_hub_gets_level_name_and_public_address(self):
        _, tokens = self.connected("ChatGPT")
        self.assertEqual(self.call(tokens["access_token"], "/ext/naota-trong-chatgpt").status_code, 200)
        self.assertEqual(hub_calls, [{"level": "full", "include_plugins": True, "include_ambient": False,
                                      "raw_vault": None, "gate": {"source": "ChatGPT", "base_url": SHOP}}])


class Files(GateCase):
    def test_damaged_book_is_set_aside(self):
        file = Path(self.box.name) / "kho.json"
        file.write_text("{gãy", encoding="utf-8")
        self.connected()
        self.assertEqual([p.read_text("utf-8") for p in Path(self.box.name).glob("kho.json.hong-*")], ["{gãy"])

    def test_unreadable_level_gives_the_least(self):
        _, tokens = self.connected()
        (Path(self.box.name) / "cai-dat.json").write_text("{gãy", encoding="utf-8")
        self.call(tokens["access_token"])
        self.assertEqual(hub_calls[-1]["level"], "suggest")

    def test_odd_rows_do_no_harm(self):
        (Path(self.box.name) / "kho.json").write_text(json.dumps(
            {"clients": {"a": 5, "b": {}}, "tokens": [], "ma": {"x": {"het": "mai"}}, "rieng": 1}), encoding="utf-8")
        self.assertEqual(self.knock(self.owner, "b", pair()[1]).status_code, 400)
        self.connected()
        self.assertEqual(self.book()["rieng"], 1)

    def test_a_crash_while_saving_keeps_the_old_book(self):
        _, tokens = self.connected()
        with mock.patch.object(part("store").os, "replace", side_effect=OSError("disk")), self.assertRaises(OSError):
            self.connected()
        self.assertEqual(self.call(tokens["access_token"]).status_code, 200)
        self.assertEqual(list(Path(self.box.name).glob("*.tmp")), [])

    def test_long_list_of_old_apps_is_trimmed_safely(self):
        grants, store = part("grants"), part("store").Store(self.box.name)
        with store.change() as book:
            book["clients"] = {f"ng1.{i}": {"duyet": i} for i in range(320)} | {"tu-ban-cu": {}}
            book["tokens"] = {"t": {"client": "ng1.0", "het": time.time() + 60}}
            grants.allow(book, {"client": "ng1.moi", "redirect_uri": TO_CLAUDE, "challenge": "c"}, time.time())
        kept = self.book()["clients"]
        self.assertEqual(len(kept), grants.CLIENTS_MAX)
        self.assertTrue({"ng1.0", "tu-ban-cu", "ng1.moi"} <= set(kept))


class RulesOfTheLivePack(GateCase):
    """Rules customers already have in 2.1.3."""

    def test_ten_addresses_of_a_thousand_characters(self):
        longest = TO_CLAUDE + "/" + "d" * (999 - len(TO_CLAUDE))
        self.assertEqual(self.register(uris=[longest]).status_code, 201)
        self.assertEqual(self.register(uris=[f"https://claude.ai/{i}" for i in range(10)]).status_code, 201)
        for uris in ([longest + "d"], [f"https://claude.ai/{i}" for i in range(11)], ["https://claude.ai/đổi"]):
            self.assertEqual(self.register(uris=uris).status_code, 400)

    def test_challenge_shape(self):
        app, good = self.register().json()["client_id"], pair()[1]
        for bad in (good[:-1], good + "A", good + "=", good[:-1] + "+", good[:-1] + "é", ""):
            self.assertEqual(parse_qs(urlsplit(self.knock(self.owner, app, bad).headers["location"]).query),
                             {"error": ["invalid_request"], "state": ["bàn 7"]}, bad)

    def test_odd_letters_at_the_token_door(self):
        app = self.register().json()["client_id"]
        for odd in ("mã-có-dấu", "\ud800"):
            for field in ("code_verifier", "client_id", "code"):
                secret, challenge = pair()
                sent = {"grant_type": "authorization_code", "client_id": app, "code_verifier": secret,
                        "code": self.code(app, challenge), "redirect_uri": TO_CLAUDE, field: odd}
                answer = self.anyone.post(f"{GATE}/oauth/token", content=json.dumps(sent),
                                          headers={"content-type": "application/json"})
                self.assertEqual((answer.status_code, answer.json()["error"]), (400, "invalid_grant"), (field, odd))

    def test_name_with_a_lone_surrogate_registers(self):
        answer = self.anyone.post(f"{GATE}/oauth/register", content=json.dumps(
            {"client_name": "Trợ lý \ud800", "redirect_uris": [TO_CLAUDE]}))
        self.assertEqual((answer.status_code, answer.json()["client_name"]), (201, "Trợ lý"))

    def test_rows_of_2_1_3_and_strangers_cannot_push_an_approved_app_out(self):
        soon = time.time() + 300
        (Path(self.box.name) / "kho.json").write_text(json.dumps({
            "clients": {"cu": {"id": "cu", "ten": "ChatGPT", "redirect_uris": [TO_CLAUDE], "tao": 1.5, "duyet": 2.5}},
            "yeu_cau": {f"tam-{chu}": {"id": f"tam-{chu}", "client": "cu", "ten": "ChatGPT", "redirect_uri": TO_CLAUDE,
                                       "state": "s", "challenge": "A" * 43, "het": soon, "chu": chu}
                        for chu in (True, False)}}), encoding="utf-8")
        for _ in range(60):
            stranger = self.register("La").json()["client_id"]
            self.knock(self.anyone, stranger, pair()[1])
            self.knock(self.anyone, "cu", pair()[1])
        self.assertEqual(self.knock(self.owner, "cu", pair()[1]).status_code, 200)
        for ticket in ("tam-True", "tam-False"):
            answer = self.owner.post(f"{GATE}/oauth/authorize", data={"yeu_cau": ticket, "tra_loi": "dong_y"},
                                     follow_redirects=False)
            self.assertIn("code=", answer.headers["location"])
        self.assertEqual(self.book()["clients"]["cu"]["tao"], 1.5)


class OwnersPage(GateCase):
    def test_says_what_is_wrong(self):
        self.assertIn(f"{SHOP}{GATE}/mcp", self.owner.get(f"{GATE}/").text)
        self.settings = {}
        self.assertIn("Tuỳ chỉnh", self.owner.get(f"{GATE}/").text)
        self.password = False
        page = self.owner.get(f"{GATE}/").text
        self.assertIn("Tài khoản của bạn", page)
        self.assertNotIn("Chép địa chỉ", page)

    def test_counts_only_living_connections(self):
        self.connected()
        _, gone = self.connected("ChatGPT")
        self.anyone.post(f"{GATE}/oauth/revoke", data={"token": gone["access_token"]})
        page = self.owner.get(f"{GATE}/").text
        self.assertIn("Đang có 1 kết nối", page)
        self.assertNotIn("<li>ChatGPT", page)

    def test_cut_all_also_ends_ids_nobody_used_yet(self):
        waiting = self.register().json()["client_id"]
        self.connected()
        self.assertEqual(self.owner.post(f"{GATE}/ngat").json(), {"ok": True, "da_ngat": 1})
        self.assertEqual(self.knock(self.owner, waiting, pair()[1]).status_code, 400)

    def test_odd_host_header_cannot_reach_headers_or_page(self):
        self.settings = {}
        answer = self.anyone.post(f"{GATE}/mcp", headers={"X-Forwarded-Host": 'a", evil="<b>'})
        self.assertNotIn("evil", answer.headers["www-authenticate"])


if __name__ == "__main__":
    unittest.main()
