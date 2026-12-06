"""8단계 화면 기능 검증 — headless Chrome/Edge + CDP (ROADMAP 6.3 E, D-063·D-066).

실행(backend/ 에서, 서버 2개를 먼저 띄운다):
  1) PYTHONPATH=. uv run python ../tools/qa/qa_api.py --serve-only      # 테스트 DB API :8000
  2) cd frontend && npm run dev                                         # vite :5173
  3) PYTHONPATH=. uv run python ../tools/qa/qa_browser.py [--browser 경로] [--headed] [--no-reset]

- D-063: 기능 오류만 본다(반응형·스타일·포커스·mermaid 제외).
- 브라우저: --browser 또는 환경변수 QA_BROWSER, 없으면 Chrome·Edge 기본 설치 경로 후보에서 찾는다.
  --remote-debugging-port=9222, 임시 --user-data-dir 로 띄우고 끝나면 종료·삭제한다.
- 시작 시 테스트 DB 를 초기화(downgrade base → upgrade head + master.csv 적재)하고 역할별 계정 4개를
  무작위 비밀번호로 만든다(출력·저장 안 함). 서버(:8000)는 같은 테스트 DB 를 써야 한다(qa_api --serve-only).
- 다운로드는 CDP Browser.setDownloadBehavior 로 임시 폴더에 받는다. 시험용 xlsx 도 임시 폴더에 만든다.
- 개발 DB 에는 접속하지 않는다. 종료 코드: 전부 통과 0, 실패 있음 1.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402
from websockets.asyncio.client import connect  # noqa: E402

import qa_common as qc  # noqa: E402
from app.core.settings import PROJECT_ROOT  # noqa: E402

FRONT = "http://localhost:5173"
API = "http://127.0.0.1:8000"
P = "2026-06-01 07:00:00"
BROWSER_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]

RESULTS: list[tuple[str, str, bool, str]] = []


def check(cat: str, name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((cat, name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {cat} | {name}" + (f" | {detail[:300]}" if detail and not ok else ""), flush=True)
    return ok


# ------------------------------------------------------------------ CDP
class CDP:
    def __init__(self, ws):
        self.ws = ws
        self.ids = itertools.count(1)
        self.pending: dict[int, asyncio.Future] = {}
        self.listeners: list = []
        self.reader = asyncio.create_task(self._read())

    async def _read(self):
        async for raw in self.ws:
            msg = json.loads(raw)
            if "id" in msg and msg["id"] in self.pending:
                fut = self.pending.pop(msg["id"])
                if not fut.done():
                    fut.set_result(msg)
            elif "method" in msg:
                for fn in list(self.listeners):
                    fn(msg)

    async def send(self, method: str, params: dict | None = None, session: str | None = None) -> dict:
        i = next(self.ids)
        fut = asyncio.get_running_loop().create_future()
        self.pending[i] = fut
        body = {"id": i, "method": method, "params": params or {}}
        if session:
            body["sessionId"] = session
        await self.ws.send(json.dumps(body))
        msg = await asyncio.wait_for(fut, 60)
        if "error" in msg:
            raise RuntimeError(f"{method}: {msg['error']}")
        return msg.get("result", {})


class Page:
    """브라우저 컨텍스트 1개(역할별 쿠키 분리) + 탭 1개."""

    def __init__(self, cdp: CDP, label: str, ctx: str, session: str, download_dir: Path):
        self.cdp, self.label, self.ctx, self.session, self.download_dir = cdp, label, ctx, session, download_dir
        self.console_errors: list[str] = []
        self.network_errors: list[str] = []
        self.dialogs: list[str] = []
        cdp.listeners.append(self._on_event)

    @classmethod
    async def open(cls, cdp: CDP, label: str, root: Path) -> Page:
        ctx = (await cdp.send("Target.createBrowserContext", {"disposeOnDetach": True}))["browserContextId"]
        tid = (await cdp.send("Target.createTarget", {"url": "about:blank", "browserContextId": ctx}))["targetId"]
        sid = (await cdp.send("Target.attachToTarget", {"targetId": tid, "flatten": True}))["sessionId"]
        dl = root / f"downloads_{label}"
        dl.mkdir(parents=True, exist_ok=True)
        page = cls(cdp, label, ctx, sid, dl)
        for m in ("Page.enable", "Runtime.enable", "Log.enable", "DOM.enable"):
            await cdp.send(m, session=sid)
        await cdp.send("Emulation.setDeviceMetricsOverride",
                       {"width": 1366, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=sid)
        await cdp.send("Browser.setDownloadBehavior",
                       {"behavior": "allow", "downloadPath": str(dl), "browserContextId": ctx, "eventsEnabled": True})
        return page

    def _on_event(self, msg: dict):
        if msg.get("sessionId") != self.session:
            return
        m, p = msg["method"], msg.get("params", {})
        if m == "Runtime.consoleAPICalled" and p.get("type") in ("error", "assert"):
            args = " ".join(str(a.get("value", a.get("description", ""))) for a in p.get("args", []))
            self.console_errors.append(f"console.{p['type']}: {args[:300]}")
        elif m == "Runtime.exceptionThrown":
            d = p.get("exceptionDetails", {})
            self.console_errors.append(f"exception: {d.get('text')} {d.get('exception', {}).get('description', '')[:300]}")
        elif m == "Log.entryAdded":
            e = p.get("entry", {})
            if e.get("level") == "error":
                line = f"{e.get('source')}: {e.get('text', '')[:200]} {e.get('url', '')}"
                (self.network_errors if e.get("source") == "network" else self.console_errors).append(line)
        elif m == "Page.javascriptDialogOpening":
            self.dialogs.append(p.get("message", ""))
            asyncio.get_running_loop().create_task(
                self.cdp.send("Page.handleJavaScriptDialog", {"accept": True}, session=self.session))

    async def js(self, expr: str, await_promise: bool = True):
        r = await self.cdp.send("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                                     "awaitPromise": await_promise}, session=self.session)
        if "exceptionDetails" in r:
            raise RuntimeError(f"JS 오류: {r['exceptionDetails'].get('text')} {expr[:120]}")
        return r.get("result", {}).get("value")

    async def wait(self, expr: str, timeout: float = 15) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            try:
                if await self.js(expr):
                    return True
            except RuntimeError:
                pass
            await asyncio.sleep(0.2)
        return False

    async def wait_text(self, text: str, timeout: float = 15) -> bool:
        return await self.wait(f"document.body && document.body.innerText.includes({json.dumps(text)})", timeout)

    async def goto(self, path: str, settle_text: str | None = None):
        await self.cdp.send("Page.navigate", {"url": FRONT + path}, session=self.session)
        await self.wait("document.readyState === 'complete'")
        if settle_text:
            await self.wait_text(settle_text)
        await self.idle()

    async def idle(self, ms: int = 400):
        """로딩 표시가 사라질 때까지 기다린다."""
        await self.wait("!document.querySelector('.state-loading') && !document.body.innerText.includes('불러오는 중')", 20)
        await asyncio.sleep(ms / 1000)

    async def text(self) -> str:
        return await self.js("document.body.innerText") or ""

    async def url(self) -> str:
        return await self.js("location.pathname + location.search")

    async def set_value(self, selector: str, value: str):
        await self.js(f"""(() => {{
          const el = document.querySelector({json.dumps(selector)});
          if (!el) throw new Error('없음 ' + {json.dumps(selector)});
          const proto = el.tagName === 'SELECT' ? HTMLSelectElement.prototype
            : el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
          Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, {json.dumps(value)});
          el.dispatchEvent(new Event('input', {{bubbles: true}}));
          el.dispatchEvent(new Event('change', {{bubbles: true}}));
          return true;
        }})()""")

    async def click(self, selector: str, text: str | None = None, nth: int = 0) -> bool:
        """selector(와 text 포함) 요소의 중심을 실제 마우스 이벤트로 클릭한다."""
        box = await self.js(f"""(() => {{
          const els = [...document.querySelectorAll({json.dumps(selector)})]
            .filter(e => {json.dumps(text)} === null || (e.innerText || e.textContent || '').includes({json.dumps(text)}));
          const el = els[{nth}];
          if (!el) return null;
          el.scrollIntoView({{block: 'center'}});
          const r = el.getBoundingClientRect();
          return {{x: r.x + r.width / 2, y: r.y + r.height / 2, disabled: !!el.disabled}};
        }})()""")
        if not box:
            return False
        for t in ("mouseMoved", "mousePressed", "mouseReleased"):
            await self.cdp.send("Input.dispatchMouseEvent", {"type": t, "x": box["x"], "y": box["y"], "button": "left",
                                                             "clickCount": 1}, session=self.session)
        return True

    async def set_file(self, selector: str, path: Path):
        r = await self.cdp.send("Runtime.evaluate", {"expression": f"document.querySelector({json.dumps(selector)})"},
                                session=self.session)
        await self.cdp.send("DOM.setFileInputFiles", {"files": [str(path)], "objectId": r["result"]["objectId"]},
                            session=self.session)

    async def login(self, acc: dict) -> bool:
        await self.goto("/login", "아이디")
        await self.wait("document.getElementById('login_id')")
        await self.set_value("#login_id", acc["login_id"])
        await self.set_value("#password", acc["password"])
        await self.click("button[type=submit]")
        return await self.wait("!location.pathname.startsWith('/login') && !!document.querySelector('#main-nav')", 15)

    async def api(self, method: str, path: str, body: dict | None = None):
        """페이지 안에서 fetch(쿠키·CSRF 포함). 화면 밖 상태 변경(경쟁 상황 재현)에 쓴다."""
        return await self.js(f"""(async () => {{
          const t = await (await fetch('{API.replace("127.0.0.1", "localhost")}/api/auth/csrf', {{credentials: 'include'}})).json();
          const r = await fetch('{API.replace("127.0.0.1", "localhost")}' + {json.dumps(path)}, {{method: {json.dumps(method)},
            credentials: 'include', headers: {{'Content-Type': 'application/json', 'X-CSRF-Token': t.csrf_token}},
            body: {json.dumps(json.dumps(body)) if body is not None else 'undefined'}}});
          return {{status: r.status, body: await r.json().catch(() => null)}};
        }})()""")


# ------------------------------------------------------------------ 보조
def find_browser(opt: str | None) -> str:
    for cand in [opt, os.environ.get("QA_BROWSER"), *BROWSER_CANDIDATES]:
        if cand and Path(cand).exists():
            return cand
    raise SystemExit("Chrome/Edge 를 찾지 못했습니다. --browser 로 경로를 지정하세요(설치는 하지 않음).")


def expected_menu_paths(role: str) -> set[str]:
    if role == "SUPER_ADMIN":
        rows = qc.sql("SELECT path FROM menus WHERE is_active=1").all()
    else:
        rows = qc.sql("SELECT m.path FROM role_menu_access a JOIN menus m ON m.code=a.menu_code "
                      "WHERE a.role_code=:r AND m.is_active=1", r=role).all()
    return {r[0] for r in rows}


class ApiSide:
    """화면 밖 상태 준비용 httpx 클라이언트(역할 계정으로 로그인)."""

    def __init__(self, acc: dict):
        self.c = httpx.Client(base_url=API, timeout=120)
        r = self.c.post("/api/auth/login", json={"login_id": acc["login_id"], "password": acc["password"]})
        r.raise_for_status()
        self.c.headers["X-CSRF-Token"] = self.c.get("/api/auth/csrf").json()["csrf_token"]

    def upload(self, content: bytes, name="station_hourly.xlsx") -> dict:
        r = self.c.post("/api/admin/results/uploads", data={"result_kind": "station_hourly", "output_pin": "station_hourly"},
                        files={"file": (name, content, "application/octet-stream")})
        return r.json()

    def apply(self, uid: str) -> httpx.Response:
        return self.c.post(f"/api/admin/results/uploads/{uid}/apply")


# ------------------------------------------------------------------ 시나리오
async def smoke_and_access(pages: dict[str, Page], accs: dict):
    cat = "E 로그인·메뉴·권한"
    for role, page in pages.items():
        ok = await page.login(accs[role])
        check(cat, f"{role} 로그인", ok, await page.url())
        await page.idle()
        hrefs = set(await page.js("[...document.querySelectorAll('#main-nav a')].map(a => a.getAttribute('href'))") or [])
        exp = expected_menu_paths(role)
        check(cat, f"{role} 메뉴 = 역할 접근권", hrefs == exp, f"화면 {sorted(hrefs)} / 기대 {sorted(exp)}")
    u, a = pages["USER"], pages["ADMIN"]
    for path in ("/admin/results", "/admin/requests", "/admin/requests/1"):
        await u.goto(path)
        check(cat, f"USER {path} 접근 차단", await u.wait_text("접근 권한이 없습니다", 8))
    await a.goto("/admin/results", "전처리 결과 관리")
    await a.idle()
    t = await a.text()
    has_form = await a.js("!!document.getElementById('res-file')")
    check(cat, "ADMIN(view만) 결과 화면: 업로드 폼 숨김·현재 결과 표시", not has_form and "현재 결과" in t and "결과 행" in t, t[:200])
    m = pages["MID_ADMIN"]
    await m.goto("/admin/results", "전처리 결과 관리")
    check(cat, "MID 결과 화면: 업로드 폼 표시", await m.wait("!!document.getElementById('res-file')"))


async def no_result_screens(pages: dict[str, Page]):
    cat = "E 결과 없음"
    u, m = pages["USER"], pages["MID_ADMIN"]
    for path in ("/dashboard", "/stations", f"/stations/01167?period_start={P}"):
        await u.goto(path)
        check(cat, f"{path} '반영된 결과가 없습니다'", await u.wait_text("반영된 결과가 없습니다", 10), (await u.text())[:200])
    await m.goto("/admin/results", "전처리 결과 관리")
    check(cat, "/admin/results 현재 결과 '반영된 결과가 없습니다'", await m.wait_text("반영된 결과가 없습니다", 10))


async def upload_flow(pages: dict[str, Page], files: dict[str, Path], side: ApiSide, make):
    cat = "E 업로드·반영"
    m = pages["MID_ADMIN"]

    async def preview(path: Path) -> str:
        await m.goto("/admin/results", "결과 업로드")
        await m.wait("!!document.getElementById('res-file')")
        await m.set_file("#res-file", path)
        await asyncio.sleep(0.3)
        await m.click("button[type=submit]", "미리보기")
        await m.wait("!document.body.innerText.includes('업로드 중…')", 60)
        await m.idle()
        return await m.text()

    t = await preview(files["broken"])
    check(cat, "손상 파일 → '파일 유형/읽기 오류: 다시 선택하세요'", "파일 유형/읽기 오류: 다시 선택하세요" in t, t[:300])
    t = await preview(files["missing_header"])
    check(cat, "헤더 누락 → '파일 내용 오류' + 열 이름", "파일 내용 오류" in t and "hour_start" in t, t[:300])

    t = await preview(files["numeric_id"])
    uid = (await m.url()).split("upload=")[-1]
    check(cat, "행 오류 미리보기: 오류 표·NUMERIC_ID·URL upload 유지", "NUMERIC_ID" in t and "upload=" in await m.url(), t[:300])
    disabled = await m.js("[...document.querySelectorAll('button')].find(b => b.innerText.trim() === '반영')?.disabled")
    check(cat, "INVALID 미리보기 '반영' 버튼 비활성", disabled is True)
    before = set(os.listdir(m.download_dir))
    clicked = await m.click("button", "오류 행 CSV 다운로드")
    got = None
    end = time.time() + 15
    while time.time() < end and got is None:
        new = [f for f in set(os.listdir(m.download_dir)) - before if not f.endswith(".crdownload")]
        got = new[0] if new else None
        await asyncio.sleep(0.3)
    data = (m.download_dir / got).read_bytes() if got else b""
    check(cat, "오류 CSV 다운로드 파일 생성(파일명·BOM·헤더·행)",
          clicked and got == f"station_hourly_errors_{uid}.csv" and data.startswith(b"\xef\xbb\xbfupload_id,row_no,column,code,message\r\n")
          and b"NUMERIC_ID" in data, f"파일 {got} {data[:80]!r}")

    t = await preview(files["valid"])
    check(cat, "정상 미리보기: 행 수·기간·앞 10행", "6,998" in t and "2026-06-01 07:00~10:00" in t, t[:400])
    n_dialog = len(m.dialogs)
    await m.click("button", "반영")
    ok = await m.wait_text("반영했습니다", 60)
    check(cat, "반영 확인 대화 표시 후 '반영했습니다'", ok and len(m.dialogs) == n_dialog + 1, f"dialogs {m.dialogs[-1:]}")
    await m.idle()
    check(cat, "반영 후 현재 결과 카드 갱신", "station_hourly.xlsx" in await m.text() and "반영된 결과가 없습니다" not in await m.text())

    t = await preview(files["valid"])
    check(cat, "같은 파일 재미리보기 SAME_AS_ACTIVE 경고 문구", "현재 반영된 결과와 내용이 같습니다" in t, t[:400])
    await m.click("button", "반영")
    check(cat, "재반영 '이미 반영됨 — 파일 정보만 바뀌었습니다'", await m.wait_text("이미 반영됨 — 파일 정보만 바뀌었습니다", 60))

    # 409 UPLOAD_STALE: 화면에서 A 미리보기 → 화면 밖에서 더 최근 B 반영 → 화면에서 A 반영
    t = await preview(files["valid"])
    ua = (await m.url()).split("upload=")[-1]
    ub = side.upload(make("changed"))["upload_id"]
    r = side.apply(ub)
    check(cat, "(준비) 더 최근 업로드 B 반영", r.status_code == 200, r.text[:200])
    await m.goto(f"/admin/results?upload={ua}", "미리보기")
    await m.idle()
    await m.click("button", "반영")
    ok = await m.wait_text("더 최근 업로드가 이미 반영되어 있습니다", 30)
    t = await m.text()
    check(cat, "409 UPLOAD_STALE 안내 + '현재 반영된 결과는 그대로 유지됩니다'", ok and "현재 반영된 결과는 그대로 유지됩니다" in t, t[:400])
    # 원본 내용으로 복원
    uc = side.upload(make("valid"))["upload_id"]
    check(cat, "(준비) 원본 결과로 복원", side.apply(uc).status_code == 200)

    # 결과 행 표 필터(쿼리 유지)
    await m.goto("/admin/results", "결과 행")
    await m.idle()
    await m.set_value("#rows-station-id", "01167")
    await m.click("button[type=submit]", "조회")
    await m.wait("location.search.includes('station_id=01167')", 10)
    await m.idle()
    rows = await m.js("[...document.querySelectorAll('table')].pop().querySelectorAll('tbody tr').length")
    check(cat, "결과 행 표 대여소 ID 필터 → 3행·URL 유지", rows == 3 and "station_id=01167" in await m.url(), f"{rows} {await m.url()}")


async def dashboard_flow(pages: dict[str, Page]):
    cat = "E 대시보드"
    u = pages["USER"]
    await u.goto("/dashboard", "출근 시간 순유출")
    await u.idle()
    t = await u.text()
    check(cat, "KPI 2개 + 보조(+1,306건·25,000건)", "+1,306건" in t and "25,000건" in t, t[:400])
    check(cat, "기간 비교 카드 +1,862 / −283 / 차이 −2,145", "+1,862건" in t and "−283건" in t and "−2,145건" in t, t[:600])
    bars = await u.js("document.querySelectorAll('.recharts-bar-rectangle').length")
    check(cat, "차트 2개 막대 렌더(3+3+10)", bars is not None and bars >= 16, str(bars))
    # 시간대 필터 → KPI·차트 동시 갱신 + URL
    await u.set_value("#dash-hour", "07")
    await u.wait("location.search.includes('hour=07')", 10)
    ok = await u.wait_text("+1,862건", 10)
    await u.idle()
    t = await u.text()
    check(cat, "시간대 07 → URL·KPI(8,661건·+1,862건) 갱신", ok and "8,661건" in t, t[:300])
    bars = await u.js("document.querySelectorAll('.recharts-bar-rectangle').length")
    hourly_bars = await u.js("document.querySelectorAll('.recharts-wrapper')[0].querySelectorAll('.recharts-bar-rectangle').length")
    check(cat, "시간대 07 → 시간대 차트가 1개 시간대(대여·반납 막대 2개)로 갱신", hourly_bars == 2, str(hourly_bars))
    dash_url = await u.url()
    # 순위 막대 클릭 → 상세(조건 유지)
    # 순위 차트는 두 번째 recharts 차트: 그 안의 첫 막대(1위)를 실제 마우스 이벤트로 클릭
    await u.js("document.querySelectorAll('.recharts-wrapper')[1].scrollIntoView({block: 'center'})")
    await asyncio.sleep(0.5)
    box = await u.js("""(() => { const r = document.querySelectorAll('.recharts-wrapper')[1]
      .querySelector('.recharts-bar-rectangle').getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + r.height / 2}; })()""")
    clicked = bool(box)
    for typ in ("mouseMoved", "mousePressed", "mouseReleased"):
        await u.cdp.send("Input.dispatchMouseEvent", {"type": typ, "x": box["x"], "y": box["y"], "button": "left",
                                                      "clickCount": 1}, session=u.session)
    ok = await u.wait("location.pathname.startsWith('/stations/')", 10)
    url = await u.url()
    check(cat, "순위 막대 클릭 → /stations/01167 (period_start·hour=07 유지)",
          ok and url.startswith("/stations/01167?") and "hour=07" in url and "period_start=" in url, f"{clicked} {url}")
    await u.idle()
    t = await u.text()
    check(cat, "상세: 시간대 07 기준 합계(+34건)", "+34건" in t, t[:300])
    # 뒤로 가기 → 대시보드 조건 복원
    await u.js("history.back()")
    await u.wait("location.pathname === '/dashboard'", 10)
    await u.idle()
    hour_val = await u.js("document.getElementById('dash-hour')?.value")
    check(cat, "뒤로 가기 → 대시보드 hour=07 복원(URL·선택값·KPI)",
          await u.url() == dash_url and hour_val == "07" and "8,661건" in await u.text(), f"{await u.url()} {hour_val}")
    # 빈 결과
    await u.goto(f"/dashboard?period_start={P}&station_id=99999")
    check(cat, "없는 대여소 → '조건에 맞는 데이터가 없습니다'", await u.wait_text("조건에 맞는 데이터가 없습니다", 10))
    # 필터 400
    await u.goto("/dashboard?hour=10")
    await u.idle()
    t = await u.text()
    check(cat, "잘못된 시간대 쿼리 → 오류 안내(0 표시 안 함)", "+1,306건" not in t and ("시간대" in t) and await u.js("!!document.querySelector('[role=alert]')"), t[:300])
    # 실패 문구: /api/dashboard 요청을 네트워크 실패로 만든 뒤 다시 시도
    await u.cdp.send("Fetch.enable", {"patterns": [{"urlPattern": "*/api/dashboard?*"}, {"urlPattern": "*/api/dashboard"}]}, session=u.session)

    def fail_dash(msg):
        if msg.get("sessionId") == u.session and msg["method"] == "Fetch.requestPaused":
            asyncio.get_running_loop().create_task(u.cdp.send("Fetch.failRequest", {"requestId": msg["params"]["requestId"],
                                                                                    "errorReason": "Failed"}, session=u.session))
    u.cdp.listeners.append(fail_dash)
    await u.goto("/dashboard")
    ok = await u.wait_text("데이터를 불러오지 못했습니다", 10)
    t = await u.text()
    check(cat, "요청 실패 → '데이터를 불러오지 못했습니다' + 다시 시도(0 표시 안 함)", ok and "다시 시도" in t and "+1,306건" not in t, t[:300])
    u.cdp.listeners.remove(fail_dash)
    await u.cdp.send("Fetch.disable", session=u.session)
    await u.click("button", "다시 시도")
    check(cat, "다시 시도 → 정상 표시", await u.wait_text("+1,306건", 10))


async def stations_flow(pages: dict[str, Page]):
    cat = "E 대여소 목록·상세"
    u = pages["USER"]
    await u.goto("/stations", "대여소 목록")
    await u.idle()
    first = await u.js("document.querySelector('tbody tr td')?.innerText")
    check(cat, "목록 기본 정렬 첫 행 01167", first == "01167", str(first))
    await u.click("#st-candidate")
    await u.click("button[type=submit]", "조회")
    await u.wait("location.search.includes('candidate_only=true')", 10)
    await u.idle()
    t = await u.text()
    check(cat, "점검 후보만 보기 → URL candidate_only·300건", "300" in t and "candidate_only=true" in await u.url(), t[:300])
    await u.click("button.sort-btn", "대여소 ID")
    await u.wait("location.search.includes('sort=station_id')", 10)
    await u.idle()
    await u.click("button, a", "다음")
    await u.wait("location.search.includes('page=2')", 10)
    await u.idle()
    list_url = await u.url()
    check(cat, "정렬·페이지 → URL(sort·page=2) 유지", "sort=station_id" in list_url and "page=2" in list_url, list_url)
    sid = await u.js("document.querySelector('tbody tr td')?.innerText")
    await u.click("tbody tr td.cell-code")
    await u.wait("location.pathname.startsWith('/stations/')", 10)
    await u.idle()
    durl = await u.url()
    check(cat, "행 클릭 → 상세(from 보존)", durl.startswith(f"/stations/{sid}?") and "from=" in durl, durl)
    await u.click("button", "목록으로")
    await u.wait("location.pathname === '/stations'", 10)
    await u.idle()
    check(cat, "'목록으로' → 같은 조건·페이지 복원", await u.url() == list_url, f"{await u.url()} vs {list_url}")
    sid2 = await u.js("document.querySelector('tbody tr td')?.innerText")
    check(cat, "복원 후 같은 목록 표시", sid2 == sid and await u.js("document.getElementById('st-candidate').checked") is True)
    await u.js("history.back()")
    await u.wait("location.pathname.startsWith('/stations/')", 10)
    await u.js("history.back()")
    await u.wait("location.pathname === '/stations'", 10)
    check(cat, "뒤로 가기 2회 → 목록 URL 복원", await u.url() == list_url, await u.url())
    await u.goto("/stations?station_name=없는대여소이름")
    check(cat, "빈 결과 → '조건에 맞는 데이터가 없습니다'", await u.wait_text("조건에 맞는 데이터가 없습니다", 10))
    await u.goto(f"/stations/99999?period_start={P}")
    check(cat, "기간에 없는 대여소 → '선택한 조건에 데이터가 없습니다'", await u.wait_text("선택한 조건에 데이터가 없습니다", 10))
    await u.goto(f"/stations/01167?period_start={P}", "대여소 상세")
    await u.idle()
    t = await u.text()
    check(cat, "후보 대여소 상세: 합계·candidate_reason", "+52건" in t and "순유출 합계 +52건이 점검 기준 +10건 이상입니다" in t, t[:400])


async def request_create_flow(pages: dict[str, Page]):
    cat = "E 점검 요청"
    u = pages["USER"]
    await u.goto(f"/stations/01167?period_start={P}", "재배치 점검 요청")
    await u.idle()
    await u.click("button[type=submit]", "재배치 점검 요청")
    check(cat, "사유 없이 등록 → '요청 사유를 입력하세요.'", await u.wait_text("요청 사유를 입력하세요.", 5))
    await u.set_value("#req-reason", "출근 시간 순유출이 큽니다.")
    await u.click("button[type=submit]", "재배치 점검 요청")
    ok = await u.wait_text("재배치 점검 요청을 등록했습니다.", 10)
    await u.idle()
    t = await u.text()
    check(cat, "등록 성공 → 안내·내 요청 '접수'·폼 대신 처리 중 안내", ok and "접수" in t and "처리 중인 요청이 있어" in t, t[:500])
    # 중복 409: 폼이 열린 상태에서 화면 밖(같은 사용자)으로 먼저 등록
    await u.goto(f"/stations/01184?period_start={P}", "재배치 점검 요청")
    await u.idle()
    await u.set_value("#req-reason", "중복 확인용 사유")
    r = await u.api("POST", "/api/stations/01184/requests", {"period_start": P, "reason": "먼저 등록"})
    check(cat, "(준비) 같은 대여소 요청 선등록 201", (r or {}).get("status") == 201, str(r))
    await u.click("button[type=submit]", "재배치 점검 요청")
    ok = await u.wait_text("이미 처리 중인 요청이 있습니다", 10)
    val = await u.js("document.getElementById('req-reason')?.value")
    check(cat, "중복 409 → '이미 처리 중인 요청이 있습니다'·입력 사유 유지", ok and val == "중복 확인용 사유", str(val))
    # 내 요청 화면
    await u.goto("/my/requests", "내 점검 요청")
    await u.idle()
    n = await u.js("document.querySelectorAll('tbody tr').length")
    check(cat, "/my/requests 목록 2건", n == 2, str(n))
    await u.click("tbody tr button.sort-btn")
    ok = await u.wait("location.search.includes('id=')", 10)
    ok2 = await u.wait_text("요청 상세", 10)
    await u.idle()
    t = await u.text()
    check(cat, "행 선택 → 상세 패널(이력·URL id)", ok and ok2 and "이력" in t, t[:300])
    await u.set_value("#my-req-status", "DONE")
    await u.click("button[type=submit]", "조회")
    await u.wait("location.search.includes('status=DONE')", 10)
    check(cat, "상태 필터 완료 → '요청 내역이 없습니다'", await u.wait_text("요청 내역이 없습니다", 10))


async def admin_request_flow(pages: dict[str, Page]):
    cat = "E 조치 요청 관리"
    a, m = pages["ADMIN"], pages["MID_ADMIN"]
    await a.goto("/admin/requests", "조치 요청 관리")
    await a.idle()
    n = await a.js("document.querySelectorAll('tbody tr').length")
    check(cat, "/admin/requests 목록 2건", n == 2, str(n))
    await a.set_value("#adm-req-status", "RECEIVED")
    await a.click("button[type=submit]", "조회")
    await a.wait("location.search.includes('status=RECEIVED')", 10)
    await a.idle()
    list_url = await a.url()
    await a.click("tbody tr td a")
    await a.wait("/^\\/admin\\/requests\\/\\d+/.test(location.pathname)", 10)
    await a.idle()
    durl = await a.url()
    rid = durl.split("/admin/requests/")[1].split("?")[0]
    check(cat, "행 클릭 → 상세(from 보존)", "from=" in durl, durl)
    await a.set_value("#req-st-status", "IN_REVIEW")
    await a.click("button[type=submit]", "저장")
    check(cat, "RECEIVED→IN_REVIEW 저장 → 변경 안내", await a.wait_text("상태를 '검토 중'(으)로 변경했습니다.", 10))
    await a.idle()
    # 409: 화면은 version 2, 화면 밖에서 MID 가 먼저 보류 처리
    r = await m.api("PUT", f"/api/admin/requests/{rid}/status", {"status": "ON_HOLD", "version": 2, "reason": "다른 관리자 보류", "relocation_qty": 3})
    check(cat, "(준비) 다른 관리자 먼저 처리 200", (r or {}).get("status") == 200, str(r)[:200])
    await a.set_value("#req-st-status", "DONE")
    await a.set_value("#req-st-reason", "완료 처리 사유")
    await a.click("button[type=submit]", "저장")
    ok = await a.wait_text("다른 관리자가 먼저 처리했습니다", 10)
    await a.idle()
    t = await a.text()
    val = await a.js("document.getElementById('req-st-reason')?.value")
    check(cat, "409 VERSION_CONFLICT 안내·current 반영(보류)·사유 유지",
          ok and "입력한 사유는 유지됩니다" in t and "보류" in t and val == "완료 처리 사유", f"{val} {t[:400]}")
    opts = await a.js("[...document.querySelectorAll('#req-st-status option')].map(o => o.value).filter(Boolean)")
    check(cat, "재조회 후 다음 상태 = ON_HOLD 의 allowed_next(IN_REVIEW)", opts == ["IN_REVIEW"], str(opts))
    await a.set_value("#req-st-status", "IN_REVIEW")
    await a.click("button[type=submit]", "저장")
    await a.wait_text("상태를 '검토 중'(으)로 변경했습니다.", 10)
    await a.idle()
    await a.set_value("#req-st-status", "DONE")
    await a.set_value("#req-st-reason", "")
    await a.click("button[type=submit]", "저장")
    check(cat, "완료 사유 없이 저장 → 필수 안내", await a.wait_text("처리 사유를 입력하세요", 5))
    await a.set_value("#req-st-reason", "현장 재배치 완료")
    await a.set_value("#req-st-qty", "1000")
    await a.click("button[type=submit]", "저장")
    check(cat, "재배치 참고 수량 1000 → 범위 안내", await a.wait_text("0~999", 5))
    await a.set_value("#req-st-qty", "12")
    await a.click("button[type=submit]", "저장")
    ok = await a.wait_text("완료된 요청입니다.", 10)
    await a.idle()
    check(cat, "IN_REVIEW→DONE 저장 → '완료된 요청입니다.'(폼 숨김)", ok and not await a.js("!!document.getElementById('req-st-status')"))
    await a.click("button", "목록으로")
    await a.wait("location.pathname === '/admin/requests'", 10)
    check(cat, "'목록으로' → 필터 URL 복원", await a.url() == list_url, f"{await a.url()} vs {list_url}")
    # 사용자 화면 반영
    u = pages["USER"]
    await u.goto("/my/requests", "내 점검 요청")
    await u.idle()
    check(cat, "사용자 내 요청에 '완료' 반영", "완료" in await u.text())


def print_table(pages: dict[str, Page]) -> int:
    print("\n=== 콘솔·네트워크 로그 ===")
    total_console = 0
    for role, p in pages.items():
        total_console += len(p.console_errors)
        for e in p.console_errors:
            print(f"  [{role}] {e}")
        print(f"  [{role}] 네트워크 오류 로그 {len(p.network_errors)}건(의도한 4xx·차단 포함)")
        for e in p.network_errors:
            print(f"     - {e}")
    check("E 콘솔", "콘솔 오류(console.error·예외) 0건", total_console == 0, f"{total_console}건")
    unexpected = [e for p in pages.values() for e in p.network_errors if "status of 5" in e]
    check("E 콘솔", "네트워크 5xx 0건", not unexpected, str(unexpected))
    cats: dict[str, list[int]] = {}
    for cat, _n, ok, _d in RESULTS:
        cats.setdefault(cat, [0, 0])[0 if ok else 1] += 1
    print("\n=== 요약 ===\n| 분류 | 통과 | 실패 |\n|---|---|---|")
    for cat, (p, f) in cats.items():
        print(f"| {cat} | {p} | {f} |")
    fails = [(c, n, d) for c, n, ok, d in RESULTS if not ok]
    print(f"\n전체 {len(RESULTS)}건, 통과 {len(RESULTS) - len(fails)}, 실패 {len(fails)}")
    for c, n, d in fails:
        print(f"  FAIL {c} | {n} | {d[:300]}")
    return 1 if fails else 0


async def run(args) -> int:
    tmp = Path(tempfile.mkdtemp(prefix="qa_browser_"))
    make_xlsx = qc.load_module("make_test_xlsx", PROJECT_ROOT / "tools" / "make_test_xlsx.py")

    def make(case: str, rows: int | None = None) -> bytes:
        return make_xlsx.build_workbook(qc.SRC_CSV, case, rows, False, False)

    files = {"valid": tmp / "station_hourly.xlsx", "numeric_id": tmp / "numeric_id.xlsx",
             "missing_header": tmp / "missing_header.xlsx", "broken": tmp / "broken.xlsx"}
    files["valid"].write_bytes(make("valid"))
    files["numeric_id"].write_bytes(make("numeric_id", 30))
    files["missing_header"].write_bytes(make("missing_header", 5))
    files["broken"].write_bytes(b"PK\x03\x04broken" * 10)

    for port, name in ((8000, "API(qa_api --serve-only)"), (5173, "vite dev")):
        if not qc.port_open(port):
            raise SystemExit(f"{name} 가 :{port} 에 없습니다.")
    if qc.port_open(9222):
        raise SystemExit("9222 포트가 사용 중입니다.")
    if not args.no_reset:
        print("테스트 DB 초기화·원본 대여소 적재…", flush=True)
        qc.reset_test_db()
        rdir = qc.upload_dir_abs(qc.DEFAULT_UPLOAD_DIR) / "results"
        if rdir.exists():
            for f in rdir.iterdir():
                f.unlink()
    accs = qc.create_accounts("qb")

    exe = find_browser(args.browser)
    profile = tmp / "profile"
    cmd = [exe, "--remote-debugging-port=9222", f"--user-data-dir={profile}", "--no-first-run",
           "--no-default-browser-check", "--disable-extensions", "--window-size=1366,900", "about:blank"]
    if not args.headed:
        cmd.insert(1, "--headless=new")
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pages: dict[str, Page] = {}
    try:
        ws_url = None
        for _ in range(60):
            try:
                ws_url = httpx.get("http://127.0.0.1:9222/json/version", timeout=1).json()["webSocketDebuggerUrl"]
                break
            except Exception:  # noqa: BLE001
                await asyncio.sleep(0.5)
        if not ws_url:
            raise SystemExit("브라우저 CDP 연결 실패")
        print(f"브라우저: {Path(exe).name}", flush=True)
        async with connect(ws_url, max_size=None) as ws:
            cdp = CDP(ws)
            for role in ("SUPER_ADMIN", "MID_ADMIN", "ADMIN", "USER"):
                pages[role] = await Page.open(cdp, role, tmp)
            side = ApiSide(accs["MID_ADMIN"])
            steps = [
                ("smoke", lambda: smoke_and_access(pages, accs)),
                ("no_result", lambda: no_result_screens(pages)),
                ("upload", lambda: upload_flow(pages, files, side, make)),
                ("dashboard", lambda: dashboard_flow(pages)),
                ("stations", lambda: stations_flow(pages)),
                ("request", lambda: request_create_flow(pages)),
                ("admin_request", lambda: admin_request_flow(pages)),
            ]
            for name, fn in steps:
                try:
                    await fn()
                except Exception as exc:  # noqa: BLE001
                    check(f"E 실행({name})", "단계 실행 중 예외", False, repr(exc)[:300])
            try:
                await cdp.send("Browser.close")
            except Exception:  # noqa: BLE001
                pass
            cdp.reader.cancel()
    finally:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(profile, ignore_errors=True)
    print(f"임시 폴더(다운로드 포함): {tmp}")
    return print_table(pages)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--no-reset", action="store_true")
    args = ap.parse_args()
    qc.test_db_url()
    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
