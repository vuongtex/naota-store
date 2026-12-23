"""The pages people see: consent, sign-in, "stopped" and the owner's own page.

Everything is inline and guarded by a one-time nonce, so a page loads nothing from elsewhere and text
that came from a stranger can never run.
"""
import json
import secrets
from html import escape

from starlette.responses import HTMLResponse

GUIDE = "https://github.com/vuongtex/naota-store/blob/main/packs/naota.gate/docs/HUONG-DAN.md"

# level: (name, what it means on the owner's page, what it means on the consent sheet)
LEVELS = {
    "full": ("Được làm hết",
             "AI làm được như chính bạn: gửi tin cho khách, đăng bài, sửa và xoá. Có việc làm rồi không lấy lại được.",
             "Xem dữ liệu, ghi chép và làm việc thật như gửi tin, đăng bài, sửa, xoá. Có việc làm rồi không lấy lại được."),
    "auto": ("Viết nháp",
             "AI xem dữ liệu, ghi chép và soạn sẵn. Nó không gửi hay đăng gì ra ngoài.",
             "Xem dữ liệu, ghi chép và soạn sẵn. Không gửi, không đăng gì ra ngoài."),
    "suggest": ("Chỉ xem",
                "AI đọc dữ liệu rồi trả lời bạn. Nó không ghi, không gửi, không sửa gì.",
                "Đọc dữ liệu để trả lời bạn. Không ghi, không gửi, không sửa gì."),
}

_STYLE = """
:root{--ground:#F4F3EF;--sheet:#fff;--ink:#0E1116;--ink-soft:#4A5058;--rule:#D5D2C8;--accent:#FCCB1D;--accent-hover:#FFB100;
--action:#006B9E;--alert:#A81F14;color-scheme:light}
:root[data-look=night]{--ground:#14171C;--sheet:#1E2229;--ink:#F4F3EF;--ink-soft:#B9BEC6;--rule:#3A404A;--action:#6CC6F2;
--alert:#FF9B90;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--ground);color:var(--ink);font:18px/1.6 "Be Vietnam Pro",system-ui,-apple-system,"Segoe UI",
Roboto,sans-serif}
main{max-width:640px;margin:0 auto;padding:28px 18px 56px}
main.hep{max-width:530px}
.hieu{font-weight:900;font-style:italic;letter-spacing:.02em;margin:0 0 18px}
.hieu::after{content:"";display:block;width:44px;height:6px;margin-top:6px;background:var(--accent)}
h1{font-size:27px;line-height:1.25;margin:0 0 12px;overflow-wrap:anywhere}
h2{font-size:20px;line-height:1.3;margin:0 0 6px}
p{margin:0 0 12px}
section,.to{background:var(--sheet);border:1px solid var(--rule);border-radius:6px;padding:20px 18px;margin:18px 0}
a{color:var(--action)}
.mo{color:var(--ink-soft)}
.luuy{border-left:5px solid var(--accent);padding:2px 0 2px 14px;margin:16px 0}
.loi{color:var(--alert);font-weight:600}
dl{margin:0}
dt{color:var(--ink-soft);font-size:16px}
dd{margin:0 0 16px;font-size:19px;font-weight:650;overflow-wrap:anywhere}
dd:last-child{margin-bottom:0}
dd small{display:block;font-size:16px;font-weight:400;margin-top:2px}
button,.nut{font:inherit;font-weight:700;min-height:48px;padding:10px 14px;border-radius:6px;cursor:pointer;
border:2px solid var(--ink);background:transparent;color:var(--ink)}
button.chinh{background:var(--accent);border-color:var(--accent);color:#0E1116}
button.chinh:hover{background:var(--accent-hover);border-color:var(--accent-hover)}
button:disabled{opacity:.55;cursor:default}
:focus-visible{outline:3px solid var(--action);outline-offset:3px}
.hang{display:flex;flex-wrap:wrap;gap:12px;margin:20px 0}
.hang button{flex:1 1 150px}
label.o{display:block;font-weight:600;margin:0 0 14px}
input[type=text],input[type=password]{display:block;width:100%;min-height:48px;margin-top:4px;padding:10px 12px;font:inherit;
color:var(--ink);background:var(--sheet);border:1px solid var(--ink-soft);border-radius:6px}
#gate-address{font-family:ui-monospace,Consolas,monospace;font-size:16px}
fieldset{border:0;margin:0;padding:0;min-width:0}
legend{padding:0;font-size:20px;font-weight:700;margin-bottom:4px}
.muc{display:flex;gap:12px;padding:14px 0;border-top:1px solid var(--rule);cursor:pointer}
.muc input{flex:none;width:24px;height:24px;margin:2px 0 0;accent-color:var(--action)}
.muc b,.muc span span{display:block}
details{border-top:1px solid var(--rule)}
summary{cursor:pointer;font-weight:700;padding:13px 0;min-height:48px}
ol{margin:0 0 14px;padding-left:24px}
li{margin-bottom:6px}
code{font-size:16px;overflow-wrap:anywhere}
ul.ten{list-style:none;padding:0;margin:0 0 14px}
dialog{max-width:420px;width:calc(100% - 36px);border:1px solid var(--rule);border-radius:6px;padding:22px 18px;
background:var(--sheet);color:var(--ink)}
dialog::backdrop{background:rgba(0,0,0,.55)}
[hidden]{display:none!important}
"""

# Follow the look the owner chose on the dashboard (same browser, same address): light, dark, or light only
# between two times of day. The day window may run past midnight, hence the modulo; an empty one is night.
_LOOK = """
try{
  const look=localStorage.getItem("naota.theme"),day=1440;
  let night=look==="dark"||look==="dim";
  if(look==="auto"){
    const saved=localStorage.getItem("naota.theme.schedule")||"";
    const [start,end]=(/^\\d{1,2}:\\d\\d-\\d{1,2}:\\d\\d$/.test(saved)?saved:"6:00-18:00").split("-")
      .map(t=>t.split(":").reduce((h,m)=>h*60+ +m,0));
    const clock=new Date(),sinceStart=(clock.getHours()*60+clock.getMinutes()-start+2*day)%day;
    night=sinceStart>=(end-start+2*day)%day;
  }
  if(night)document.documentElement.dataset.look="night";
}catch(blocked){}"""


def _page(title: str, body: str, script: str = "", status: int = 200, narrow: bool = True) -> HTMLResponse:
    nonce = secrets.token_urlsafe(16)
    text = (f'<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>{escape(title)}</title>'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="robots" content="noindex">'
            f'<style nonce="{nonce}">{_STYLE}</style><script nonce="{nonce}">{_LOOK}</script></head>'
            f'<body><main{" class=hep" if narrow else ""}><p class="hieu">NAOTA</p>{body}</main>'
            + (f'<script nonce="{nonce}">{script}</script>' if script else "") + "</body></html>")
    # No form-action: browsers also apply it to the redirect that follows the form, and the AI's site
    # may send the owner on to another of its addresses.
    policy = (f"default-src 'none'; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; "
              "connect-src 'self'; img-src 'self'; base-uri 'none'; frame-ancestors 'none'")
    return HTMLResponse(text, status_code=status, headers={
        "Content-Security-Policy": policy,
        "X-Frame-Options": "DENY",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        # Not no-referrer: browsers would then send "Origin: null" with the form and the core refuses it.
        "Referrer-Policy": "same-origin",
    })


def stopped(title: str, what_now: str) -> HTMLResponse:
    return _page(title, f"<h1>{escape(title)}</h1><p>{escape(what_now)}</p>", status=400)


# --- consent

def consent(action: str, consent_id: str, name: str, back, level: str) -> HTMLResponse:
    label, _, may = LEVELS[level]
    shown = f"“{escape(name)}”" if name else "Không ghi tên"
    where = escape(back.host + (f":{back.port}" if back.port else ""))
    if back.local:
        where += "<small>Đây là chính chiếc máy bạn đang ngồi.</small>"
        care = ("<b>Bạn có đang mở một phần mềm AI trên máy này không?</b> Phần mềm nào trên máy cũng có thể nhận quyền "
                "theo đường này. Nếu không phải bạn vừa bấm kết nối, hãy chọn Từ chối.")
    else:
        care = ("<b>Chỉ đồng ý khi chính bạn vừa bấm kết nối.</b> Có người gửi cho bạn đường dẫn này thì hãy chọn "
                "Từ chối.")
    return _page("Xin vào NAOTA", f"""
<h1>Có ứng dụng xin vào NAOTA của bạn</h1>
<div class="to"><dl>
<dt>Tên nó tự khai</dt><dd>{shown}<small class="mo">NAOTA không kiểm được tên này.</small></dd>
<dt>Quyền sẽ gửi tới</dt><dd>{where}</dd>
<dt>Nó sẽ được: {escape(label)}</dt><dd><small>{escape(may)}</small></dd>
</dl></div>
<p class="luuy">{care}</p>
<form method="post" action="{escape(action)}">
<input type="hidden" name="yeu_cau" value="{escape(consent_id)}">
<div class="hang"><button class="chinh" type="submit" name="tra_loi" value="dong_y">Đồng ý cho vào</button>
<button type="submit" name="tra_loi" value="tu_choi">Từ chối</button></div></form>
<p class="mo">Đồng ý rồi vẫn đổi ý được. Trang Naota Gate có chỗ đổi mức quyền và ngắt kết nối.</p>""")


_SIGN_IN_SCRIPT = """
const f=document.getElementById("signin-form"),bao=document.getElementById("signin-note"),o2=document.getElementById("signin-code"),
nut=f.querySelector("button");
f.hidden=false;
f.addEventListener("submit",async e=>{
  e.preventDefault();bao.textContent="";nut.disabled=true;
  try{
    const r=await fetch("/auth/login",{method:"POST",body:new URLSearchParams(new FormData(f))});
    const j=await r.json().catch(()=>({}));
    if(r.ok&&j.ok){location.reload();return}
    if(j.needs_2fa){o2.hidden=false;o2.querySelector("input").focus()}
    bao.textContent=j.error||"Chưa đăng nhập được. Bạn thử lại nhé.";
  }catch(err){bao.textContent="Không gọi được NAOTA. Bạn kiểm tra mạng rồi thử lại."}
  nut.disabled=false;
});"""


def sign_in() -> HTMLResponse:
    return _page("Đăng nhập NAOTA", """
<h1>Đăng nhập để xem ai đang xin vào</h1>
<p>Một ứng dụng AI muốn kết nối với NAOTA. Bạn đăng nhập trước, sau đó mới chọn cho vào hay không.</p>
<noscript><p class="luuy">Trình duyệt đang tắt JavaScript. Hãy <a href="/">mở NAOTA và đăng nhập</a>, rồi tải lại
trang này.</p></noscript>
<form id="signin-form" class="to" method="post" action="/auth/login" hidden>
<label class="o">Tên đăng nhập<input type="text" name="username" autocomplete="username" autocapitalize="none"
spellcheck="false" required autofocus></label>
<label class="o">Mật khẩu<input type="password" name="password" autocomplete="current-password" required></label>
<label class="o" id="signin-code" hidden>Mã xác thực 2 lớp<input type="text" name="code" autocomplete="one-time-code"
autocapitalize="none" spellcheck="false"></label>
<p id="signin-note" class="loi" role="alert"></p>
<button class="chinh" type="submit">Đăng nhập</button></form>""", _SIGN_IN_SCRIPT)


# --- the owner's page

_OWNER_SCRIPT = """
const goc=__GOC__,$=id=>document.getElementById(id);
async function gui(duong,du){
  const r=await fetch(goc+duong,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(du||{})})
    .catch(()=>{throw new Error("Bạn kiểm tra mạng rồi thử lại.")});
  const j=await r.json().catch(()=>({}));
  if(!r.ok||!j.ok)throw new Error(r.status===401?"Bạn đã bị đăng xuất. Hãy mở lại NAOTA và đăng nhập.":j.error||"");
  return j;
}
function noi(o,chu,loi){o.textContent=chu;o.className=loi?"loi":"mo"}
const chep=$("copy-address");
if(chep)chep.addEventListener("click",async()=>{
  const o=$("gate-address");
  try{await navigator.clipboard.writeText(o.value);noi($("copy-note"),"Đã chép. Giờ bạn dán vào ChatGPT hoặc Claude.")}
  catch(e){o.focus();o.select();noi($("copy-note"),"Địa chỉ đã được bôi đen. Bạn nhấn giữ hoặc bấm Ctrl+C để chép.")}
});
let dang=document.querySelector("input[name=muc_quyen]:checked");
document.querySelectorAll("input[name=muc_quyen]").forEach(o=>o.addEventListener("change",async()=>{
  noi($("level-note"),"Đang lưu...");$("level-choices").disabled=true;
  try{await gui("cai-dat",{muc_quyen:o.value});dang=o;noi($("level-note"),"Đã lưu. Áp dụng từ lần AI gọi kế tiếp.")}
  catch(e){dang.checked=true;noi($("level-note"),"Chưa lưu được, mức quyền vẫn như cũ. "+e.message,true)}
  $("level-choices").disabled=false;(document.querySelector("input[name=muc_quyen]:checked")||o).focus();
}));
$("cut-open").addEventListener("click",()=>$("cut-dialog").showModal());
$("cut-cancel").addEventListener("click",()=>$("cut-dialog").close());
$("cut-confirm").addEventListener("click",async()=>{
  $("cut-confirm").disabled=true;
  try{await gui("ngat");$("link-count").textContent="Chưa có kết nối nào.";$("link-list").replaceChildren();
    noi($("cut-note"),"Đã ngắt hết. Muốn dùng lại thì vào ChatGPT hoặc Claude kết nối lại.")}
  catch(e){noi($("cut-note"),"Chưa ngắt được, các kết nối vẫn còn. "+e.message,true)}
  $("cut-confirm").disabled=false;$("cut-dialog").close();
});"""

_HOW_TO = """
<section><h2>Dán ở đâu?</h2>
<details><summary>ChatGPT</summary><ol>
<li>Dùng máy tính, mở <b>chatgpt.com/plugins</b>.</li>
<li>Bấm dấu cộng, chọn <b>Add custom MCP server</b>.</li>
<li>Đặt tên là NAOTA. Dán địa chỉ vào ô <b>Server URL</b>.</li>
<li>Phần đăng nhập chọn <b>OAuth</b>. Đọc cảnh báo, đánh dấu ô xác nhận, rồi bấm <b>Create as a plugin</b>.</li>
<li>Khi trang NAOTA hiện ra, bấm <b>Đồng ý cho vào</b>.</li></ol>
<p class="mo">Không thấy nút này? Có thể gói ChatGPT của bạn chưa có tính năng đó. Phần hướng dẫn nói rõ hơn.</p></details>
<details><summary>Claude</summary><ol>
<li>Mở <b>claude.ai/customize/connectors</b>.</li>
<li>Bấm <b>Add</b>, chọn <b>Add custom connector</b>.</li>
<li>Dán địa chỉ, bấm <b>Continue</b>, rồi bấm <b>Add</b>.</li>
<li>Bấm <b>Connect</b>. Khi trang NAOTA hiện ra, bấm <b>Đồng ý cho vào</b>.</li></ol></details>
<details><summary>Claude Code (cho người viết phần mềm)</summary><ol>
<li>Chạy lệnh: <code>claude mcp add --transport http naota __DIACHI__</code></li>
<li>Mở Claude Code, gõ <code>/mcp</code>, chọn naota rồi đăng nhập trên trình duyệt.</li></ol></details>
</section>"""


def _state(address: str, has_password: bool) -> str:
    """One sentence on whether the door works, and the repair when it does not."""
    if not has_password:
        return ('<p class="luuy"><b>Cửa đang đóng vì NAOTA chưa có mật khẩu.</b> Hãy mở NAOTA, vào trang '
                '<b>Tài khoản</b> (hay Tài khoản của bạn) và đặt mật khẩu. Có mật khẩu thì chỉ mình bạn mới cho AI vào được.</p>')
    if not address.startswith("https://"):
        return ('<p class="luuy"><b>ChatGPT và Claude chưa gọi được địa chỉ này.</b> Hai bên chỉ nhận địa chỉ bắt đầu '
                'bằng https. Hãy mở NAOTA, vào trang <b>Tuỳ chỉnh</b> (hay Cài đặt), gắn tên miền của bạn, rồi quay lại đây.</p>')
    return "<p>Cửa đang mở. Chép địa chỉ dưới đây, dán vào ChatGPT hoặc Claude, rồi đồng ý một lần là dùng được.</p>"


def owner(base: str, address: str, level: str, names: dict, has_password: bool) -> HTMLResponse:
    paste = f"""
<section><label class="o" for="gate-address">Địa chỉ NAOTA của bạn</label>
<input type="text" id="gate-address" readonly value="{escape(address)}">
<div class="hang"><button id="copy-address" class="chinh" type="button">Chép địa chỉ</button></div>
<p id="copy-note" class="mo" role="status"></p></section>""" + _HOW_TO.replace("__DIACHI__", escape(address))
    choices = "".join(
        f'<label class="muc"><input type="radio" name="muc_quyen" value="{key}"{" checked" if key == level else ""}>'
        f"<span><b>{escape(name)}</b><span>{escape(meaning)}</span></span></label>"
        for key, (name, meaning, _) in LEVELS.items())
    total = sum(names.values())
    count = f"Đang có {total} kết nối." if total else "Chưa có kết nối nào."
    rows = "".join(f"<li>{escape(name)}: {many}</li>" for name, many in sorted(names.items()))
    body = f"""
<h1>Cho ChatGPT và Claude dùng NAOTA</h1>
{_state(address, has_password)}
<noscript><p class="luuy">Trang này cần JavaScript để lưu và ngắt kết nối. Hãy bật lên rồi tải lại trang.</p></noscript>
{paste if has_password else ""}
<section><fieldset id="level-choices"><legend>AI bên ngoài được làm tới đâu?</legend>
<p class="mo">Áp dụng chung cho mọi AI đã kết nối. Đổi xong không phải kết nối lại.</p>{choices}</fieldset>
<p id="level-note" class="mo" role="status"></p></section>
<section><h2>Đang kết nối</h2><p id="link-count">{count}</p><ul id="link-list" class="ten">{rows}</ul>
<button id="cut-open" type="button">Ngắt tất cả</button><p id="cut-note" class="mo" role="status"></p></section>
<p><a href="{GUIDE}" target="_blank" rel="noopener noreferrer">Đọc hướng dẫn đầy đủ</a> &nbsp; <a href="/">Về NAOTA</a></p>
<dialog id="cut-dialog" aria-labelledby="cut-title"><h2 id="cut-title">Ngắt tất cả AI?</h2>
<p>ChatGPT, Claude và mọi AI khác sẽ mất quyền vào NAOTA ngay. Muốn dùng lại thì phải kết nối lại từ đầu.</p>
<div class="hang"><button id="cut-cancel" type="button">Để nguyên</button>
<button id="cut-confirm" class="chinh" type="button">Ngắt hết</button></div></dialog>"""
    script = _OWNER_SCRIPT.replace("__GOC__", json.dumps(base).replace("<", "\\u003c"))
    return _page("Naota Gate", body, script, narrow=False)
