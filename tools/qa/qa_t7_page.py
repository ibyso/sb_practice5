"""11단계(T7-1) 주소 page 값 정규화 검증 — headless Chrome/CDP + Network 요청 쿼리 확인 (ROADMAP 11.2, D-075·D-066).

실행(backend/ 에서, 서버 2개를 먼저 띄운다. qa_browser.py 를 먼저 돌려 결과 데이터가 적용된 테스트 DB 를 전제로 한다):
  1) PYTHONPATH=. uv run python ../tools/qa/qa_api.py --serve-only      # 테스트 DB API :8000
  2) cd frontend && npm run dev                                         # vite :5173
  3) PYTHONPATH=. uv run python ../tools/qa/qa_t7_page.py [--browser 경로]

- 테스트 DB 초기화는 하지 않는다. 계정(역할별 4개 + 회원 목록 2페이지용 추가 계정)과 점검 요청(2페이지용)을 테스트 DB 에 추가한다.
- 화면 6개(회원·별도 데이터·결과·대여소·조치 요청·내 요청)에서 ?page=2 / 05 / 0 / -1 / abc / 큰 수 를 열어
  표시 페이지(aria-current), API 요청의 page 쿼리, 오류 화면·콘솔 오류를 본다.
- 개발 DB 에는 접속하지 않는다. 종료 코드: 전부 통과 0, 실패 있음 1.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402
from websockets.asyncio.client import connect  # noqa: E402

import qa_browser as qb  # noqa: E402
import qa_common as qc  # noqa: E402

API = qb.API
check = qb.check
INVALID = ["05", "0", "-1", "abc", "99999999999999999999"]

# (이름, 화면 경로, 기본 쿼리, API 경로, 역할)
SCREENS = [
    ("회원 목록", "/admin/members", "", "/api/admin/members", "SUPER_ADMIN"),
    ("별도 데이터 관리", "/admin/raw", "tab=stations&", "/api/admin/raw/stations", "SUPER_ADMIN"),
    ("결과 관리", "/admin/results", "", "/api/admin/results/rows", "SUPER_ADMIN"),
    ("대여소 목록", "/stations", "", "/api/stations", "SUPER_ADMIN"),
    ("조치 요청 목록", "/admin/requests", "", "/api/admin/requests", "ADMIN"),
    ("내 요청", "/my/requests", "", "/api/my/requests", "USER"),
]


def login(acc: dict) -> httpx.Client:
    c = httpx.Client(base_url=API, timeout=120)
    r = c.post("/api/auth/login", json={"login_id": acc["login_id"], "password": acc["password"]})
    r.raise_for_status()
    c.headers["X-CSRF-Token"] = c.get("/api/auth/csrf").json()["csrf_token"]
    return c


def prepare(accs: dict) -> dict[str, int]:
    """2페이지 이상이 나오도록 테스트 DB 데이터를 보충하고 각 목록의 total 을 돌려준다."""
    sup = login(accs["SUPER_ADMIN"])
    while sup.get("/api/admin/members", params={"page": 1, "size": 20}).json()["total"] <= 40:
        qc.create_accounts("qpx")
    usr = login(accs["USER"])
    st = usr.get("/api/stations", params={"page": 1, "size": 50}).json()
    period = (st.get("filter") or {}).get("period_start")
    made = 0
    for s in st.get("items", []):
        if made >= 25:
            break
        r = usr.post(f"/api/stations/{s['station_id']}/requests", json={"period_start": period, "reason": "page 검증용"})
        made += r.status_code == 201
    adm = login(accs["ADMIN"])
    totals = {
        "/api/admin/members": sup.get("/api/admin/members", params={"size": 20}).json()["total"],
        "/api/admin/raw/stations": sup.get("/api/admin/raw/stations", params={"size": 20}).json()["total"],
        "/api/admin/results/rows": sup.get("/api/admin/results/rows", params={"size": 20}).json()["total"],
        "/api/stations": usr.get("/api/stations", params={"size": 20}).json()["total"],
        "/api/admin/requests": adm.get("/api/admin/requests", params={"size": 20}).json()["total"],
        "/api/my/requests": usr.get("/api/my/requests", params={"size": 20}).json()["total"],
    }
    print(f"요청 생성 {made}건, 목록 total: {totals}", flush=True)
    return totals


class Net:
    """세션별 API 요청 URL 수집(CDP Network.requestWillBeSent)."""

    def __init__(self, page: qb.Page):
        self.page, self.urls = page, []
        page.cdp.listeners.append(self._on)

    def _on(self, msg):
        if msg.get("sessionId") == self.page.session and msg.get("method") == "Network.requestWillBeSent":
            u = msg["params"]["request"]["url"]
            if ":8000/api/" in u and msg["params"]["request"]["method"] == "GET":
                self.urls.append(u)

    def pages_for(self, api_path: str) -> list[str]:
        out = []
        for u in self.urls:
            p = urlparse(u)
            if p.path == api_path:
                out.append(",".join(parse_qs(p.query).get("page", ["<없음>"])))
        return out


async def shown_page(pg: qb.Page) -> str | None:
    return await pg.js("(() => { const e = document.querySelector('.pagination [aria-current=page]'); return e ? e.innerText : null; })()")


async def error_shown(pg: qb.Page) -> str | None:
    return await pg.js("(() => { const e = document.querySelector('.state-error, [role=alert].state'); return e ? e.innerText.slice(0, 200) : null; })()")


async def open_case(pg: qb.Page, net: Net, path: str):
    net.urls.clear()
    c0, n0 = len(pg.console_errors), len(pg.network_errors)
    await pg.goto(path)
    await pg.wait("!!document.querySelector('.pagination [aria-current=page]') || !!document.querySelector('.state-error')", 15)
    await pg.idle(600)
    return pg.console_errors[c0:] + pg.network_errors[n0:]


async def screen_cases(pg: qb.Page, net: Net, name, path, base, api_path, total):
    cat = f"T7 {name}"
    if total > 20:
        errs = await open_case(pg, net, f"{path}?{base}page=2")
        sp, ap, er = await shown_page(pg), net.pages_for(api_path), await error_shown(pg)
        check(cat, "?page=2 → 2페이지 표시·API page=2", bool(sp and sp.startswith("2 /")) and ap and set(ap) == {"2"} and not er and not errs,
              f"표시={sp} API={ap} 오류={er} 콘솔={errs}")
        print(f"    {name} page=2: 표시={sp} API page={ap}", flush=True)
    else:
        errs = await open_case(pg, net, f"{path}?{base}page=2")
        print(f"    {name} page=2: 데이터 {total}건(1페이지뿐), API page={net.pages_for(api_path)}", flush=True)
        check(cat, f"?page=2 (데이터 {total}건, 1페이지뿐) 요청 쿼리 기록", True, "")
    for v in INVALID:
        errs = await open_case(pg, net, f"{path}?{base}page={v}")
        sp, ap, er = await shown_page(pg), net.pages_for(api_path), await error_shown(pg)
        ok = bool(sp and sp.startswith("1 /")) and ap and set(ap) == {"1"} and not er and not errs
        check(cat, f"?page={v} → 1페이지·API page=1·오류 없음", ok, f"표시={sp} API={ap} 오류={er} 콘솔={errs}")
        print(f"    {name} page={v}: 표시={sp} API page={ap} 오류={er} 콘솔={len(errs)}", flush=True)


async def pager_and_back(pg: qb.Page, net: Net, name, path, base, api_path, detail_sel, back_text):
    cat = f"T7 이동·복귀 {name}"
    await open_case(pg, net, f"{path}?{base.rstrip('&')}" if base else path)
    net.urls.clear()
    await pg.click(".pagination button", "다음")
    await pg.wait("location.search.includes('page=2')", 10)
    await pg.idle(600)
    sp, ap, url = await shown_page(pg), net.pages_for(api_path), await pg.url()
    check(cat, "'다음' → URL page=2·표시 2·API page=2", "page=2" in url and bool(sp and sp.startswith("2 /")) and set(ap) == {"2"},
          f"url={url} 표시={sp} API={ap}")
    net.urls.clear()
    await pg.click(".pagination button", "이전")
    await pg.wait("!location.search.includes('page=2')", 10)
    await pg.idle(600)
    sp, ap, url = await shown_page(pg), net.pages_for(api_path), await pg.url()
    check(cat, "'이전' → 1페이지·API page=1", bool(sp and sp.startswith("1 /")) and set(ap) == {"1"}, f"url={url} 표시={sp} API={ap}")
    # 2페이지에서 상세 → 목록으로
    await open_case(pg, net, f"{path}?{base}page=2")
    list_url = await pg.url()
    clicked = await pg.click(detail_sel)
    await pg.wait(f"location.pathname !== {json.dumps(path)}", 10)
    await pg.idle(600)
    durl = await pg.url()
    net.urls.clear()
    back = await pg.click("a, button", back_text)
    await pg.wait(f"location.pathname === {json.dumps(path)}", 10)
    await pg.wait("!!document.querySelector('.pagination [aria-current=page]')", 10)
    await pg.idle(600)
    sp, ap, url = await shown_page(pg), net.pages_for(api_path), await pg.url()
    check(cat, "2페이지 → 상세 → '목록으로' → page=2 유지·API page=2",
          clicked and back and "page=2" in url and bool(sp and sp.startswith("2 /")) and set(ap) == {"2"},
          f"목록={list_url} 상세={durl} 복귀={url} 표시={sp} API={ap}")
    print(f"    {name}: 목록={list_url} 상세={durl} 복귀={url} 표시={sp} API={ap}", flush=True)


async def run(args) -> int:
    for port in (8000, 5173):
        if not qc.port_open(port):
            raise SystemExit(f":{port} 서버가 없습니다.")
    if qc.port_open(9222):
        raise SystemExit("9222 포트가 사용 중입니다.")
    accs = qc.create_accounts("qp")
    totals = prepare(accs)
    tmp = Path(tempfile.mkdtemp(prefix="qa_t7_"))
    exe = qb.find_browser(args.browser)
    profile = tmp / "profile"
    proc = subprocess.Popen([exe, "--headless=new", "--remote-debugging-port=9222", f"--user-data-dir={profile}",
                             "--no-first-run", "--no-default-browser-check", "--disable-extensions", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pages: dict[str, qb.Page] = {}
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
        async with connect(ws_url, max_size=None) as ws:
            cdp = qb.CDP(ws)
            nets: dict[str, Net] = {}
            for role in ("SUPER_ADMIN", "ADMIN", "USER"):
                pages[role] = await qb.Page.open(cdp, role, tmp)
                await cdp.send("Network.enable", session=pages[role].session)
                nets[role] = Net(pages[role])
                check("T7 준비", f"{role} 로그인", await pages[role].login(accs[role]))
            for name, path, base, api_path, role in SCREENS:
                try:
                    await screen_cases(pages[role], nets[role], name, path, base, api_path, totals[api_path])
                except Exception as exc:  # noqa: BLE001
                    check(f"T7 {name}", "실행 중 예외", False, repr(exc)[:300])
            for name, path, api_path, role, sel, back in [
                ("회원 목록", "/admin/members", "/api/admin/members", "SUPER_ADMIN", "tbody tr a", "목록으로"),
                ("대여소 목록", "/stations", "/api/stations", "SUPER_ADMIN", "tbody tr a", "목록으로"),
                ("조치 요청 목록", "/admin/requests", "/api/admin/requests", "ADMIN", "tbody tr a", "목록으로"),
            ]:
                try:
                    await pager_and_back(pages[role], nets[role], name, path, "", api_path, sel, back)
                except Exception as exc:  # noqa: BLE001
                    check(f"T7 이동·복귀 {name}", "실행 중 예외", False, repr(exc)[:300])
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
        shutil.rmtree(tmp, ignore_errors=True)
    fails = [r for r in qb.RESULTS if not r[2]]
    print(f"\n전체 {len(qb.RESULTS)}건, 통과 {len(qb.RESULTS) - len(fails)}, 실패 {len(fails)}")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser")
    args = ap.parse_args()
    qc.test_db_url()
    return asyncio.run(run(args))


if __name__ == "__main__":
    sys.exit(main())
