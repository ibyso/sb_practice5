"""10단계(T6-1~T6-4) 통합 검증 — 실서버 HTTP + headless Chrome/CDP (ROADMAP 10.5, D-066).

실행(backend/ 에서, 서버 2개를 먼저 띄운다):
  1) PYTHONPATH=. uv run python ../tools/qa/qa_api.py --serve-only      # 테스트 DB API :8000
  2) cd frontend && npm run dev                                         # vite :5173 (StrictMode)
  3) PYTHONPATH=. uv run python ../tools/qa/qa_t6.py [--browser 경로] [--repeat 5] [--no-reset]

- B: 세션 만료 안내(10.1) — AUTH_REQUIRED(쿠키 삭제)·TOKEN_EXPIRED(DB 만료 시각 조작)·비활성화 경로, 안내 해제 조건.
- C: 권한 회수 기록(10.2), STATION_NOT_FOUND 정렬 규칙(10.3), 정수 파라미터(10.4) API·화면.
- 테스트 DB 만 쓴다(qa_common). 계정 비밀번호는 무작위·메모리에만. 종료 코드: 전부 통과 0, 실패 1.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import httpx  # noqa: E402
from openpyxl import load_workbook  # noqa: E402
from websockets.asyncio.client import connect  # noqa: E402

import qa_browser as qb  # noqa: E402
import qa_common as qc  # noqa: E402
from app.core.settings import PROJECT_ROOT  # noqa: E402

API = qb.API
NOTICE = "세션이 만료되었습니다. 다시 로그인하세요."
INT_MSG = "0 이상의 정수(앞자리 0 없이)로 입력하세요."
RESULTS = qb.RESULTS
check = qb.check


# ------------------------------------------------------------------ HTTP 도우미
def client(acc: dict | None = None) -> httpx.Client:
    c = httpx.Client(base_url=API, timeout=120)
    if acc:
        r = c.post("/api/auth/login", json={"login_id": acc["login_id"], "password": acc["password"]})
        r.raise_for_status()
        c.headers["X-CSRF-Token"] = c.get("/api/auth/csrf").json()["csrf_token"]
    return c


def body_of(r: httpx.Response):
    try:
        return r.json()
    except Exception:  # noqa: BLE001
        return None


# ------------------------------------------------------------------ C1 권한 회수 기록 (10.2)
def c1_revoke(accs: dict):
    cat = "C1 권한회수"
    snap = qc.sql("SELECT @@innodb_snapshot_isolation").scalar()
    print(f"  innodb_snapshot_isolation={snap}", flush=True)
    sup = client(accs["SUPER_ADMIN"])
    row = qc.sql("SELECT role_code, menu_code FROM role_menu_access WHERE role_code='ADMIN' ORDER BY menu_code LIMIT 1").first()
    frow = qc.sql("SELECT role_code, menu_code, function_code FROM role_function_grants WHERE role_code='ADMIN' "
                  "ORDER BY menu_code, function_code LIMIT 1").first()
    check(cat, "대상 행 존재(ADMIN 메뉴·기능 권한)", row is not None and frow is not None, f"{row} {frow}")
    if row is None or frow is None:
        return

    def logs(action: str) -> int:
        return qc.sql("SELECT COUNT(*) FROM permission_change_logs WHERE action=:a", a=action).scalar()

    cases = [
        ("menu", "/api/admin/permissions/menu-access", {"role_code": row[0], "menu_code": row[1]}, "REVOKE_MENU"),
        ("function", "/api/admin/permissions/function",
         {"role_code": frow[0], "menu_code": frow[1], "function_code": frow[2]}, "REVOKE_FUNCTION"),
    ]
    for label, path, base, action in cases:
        # 순차 2회
        before = logs(action)
        r1 = sup.put(path, json={**base, "granted": False})
        r2 = sup.put(path, json={**base, "granted": False})
        after = logs(action)
        check(cat, f"{label}: 순차 회수 2회 → 200·200", (r1.status_code, r2.status_code) == (200, 200),
              f"{r1.status_code} {r2.status_code} {r1.text[:200]}")
        check(cat, f"{label}: 순차 회수 기록 1건", after - before == 1, f"증가 {after - before}")
        # 동시 회수(라운드 반복)
        statuses: list[int] = []
        bad_rounds = []
        clients = [client(accs["SUPER_ADMIN"]) for _ in range(3)]
        for rnd in range(10):
            g = sup.put(path, json={**base, "granted": True})
            if g.status_code != 200:
                bad_rounds.append(f"grant {g.status_code}")
                continue
            before = logs(action)
            barrier = threading.Barrier(len(clients))
            out: list[int] = [0] * len(clients)

            def worker(i: int, c=None):
                barrier.wait()
                out[i] = clients[i].put(path, json={**base, "granted": False}).status_code

            ths = [threading.Thread(target=worker, args=(i,)) for i in range(len(clients))]
            for t in ths:
                t.start()
            for t in ths:
                t.join()
            statuses.extend(out)
            inc = logs(action) - before
            if inc != 1:
                bad_rounds.append(f"round{rnd} 기록 {inc}건 {out}")
        dist = {s: statuses.count(s) for s in sorted(set(statuses))}
        print(f"  {label} 동시 회수 3건×10회 상태 분포: {dist}", flush=True)
        check(cat, f"{label}: 동시 회수 500 없음·응답 200/409만", set(statuses) <= {200, 409}, str(dist))
        check(cat, f"{label}: 동시 회수 라운드마다 기록 정확히 1건", not bad_rounds, "; ".join(bad_rounds))
        sup.put(path, json={**base, "granted": True})  # 원상 복구
        for c in clients:
            c.close()


# ------------------------------------------------------------------ C2 STATION_NOT_FOUND (10.3)
def c2_station_case(accs: dict, tmp: Path):
    cat = "C2 대여소대소문자"
    qc.sql("INSERT INTO raw_stations (import_file_id, source_row_no, loaded_at, station_id, station_name, "
           "region_id, region_name, capacity) SELECT id, 99999, loaded_at, 'ST-A', '테스트', 'R', 'R', 10 "
           "FROM raw_import_files WHERE file_kind='STATIONS' ORDER BY loaded_at DESC, id DESC LIMIT 1")
    make_xlsx = qc.load_module("make_test_xlsx", PROJECT_ROOT / "tools" / "make_test_xlsx.py")
    base = make_xlsx.build_workbook(qc.SRC_CSV, "valid", 1, False, False)

    def with_id(sid: str) -> bytes:
        wb = load_workbook(io.BytesIO(base))
        ws = wb.active
        header = [c.value for c in ws[1]]
        ws.cell(row=2, column=header.index("station_id") + 1, value=sid)
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    mid = client(accs["MID_ADMIN"])

    def upload(content: bytes) -> dict:
        r = mid.post("/api/admin/results/uploads", data={"result_kind": "station_hourly", "output_pin": "station_hourly"},
                     files={"file": ("station_hourly.xlsx", content, "application/octet-stream")})
        return {"http": r.status_code, **(body_of(r) or {})}

    def codes(p: dict) -> list:
        return [(e.get("row"), e.get("column"), e.get("code")) for e in p.get("errors", [])]

    for sid, expect_ok in (("st-a", True), ("ST-A", True), ("St-A", True), ("st-b", False)):
        p = upload(with_id(sid))
        cs = codes(p)
        nf = any(c[2] == "STATION_NOT_FOUND" for c in cs)
        prev_sid = (p.get("preview_rows") or [{}])[0].get("station_id")
        if expect_ok:
            check(cat, f"파일 '{sid}'(원본 'ST-A') → STATION_NOT_FOUND 없음·VALID",
                  p["http"] == 201 and not nf and p.get("status") == "VALID", f"{p['http']} {p.get('status')} {cs}")
            check(cat, f"파일 '{sid}' 미리보기 값 원문 유지", prev_sid == sid, str(prev_sid))
        else:
            check(cat, f"파일 '{sid}'(원본 없음) → STATION_NOT_FOUND", nf, f"{p['http']} {p.get('status')} {cs}")
    mid.close()


# ------------------------------------------------------------------ C3 정수 파라미터 (10.4)
def c3_int_params(accs: dict):
    cat = "C3 정수파라미터"
    sup = client(accs["SUPER_ADMIN"])
    usr = client(accs["USER"])
    anon = client()
    sup_id = accs["SUPER_ADMIN"]["id"]

    def expect(c: httpx.Client, method: str, path: str, status: int, field: str | None = None, label: str = ""):
        r = c.request(method, path)
        b = body_of(r) or {}
        ok = r.status_code == status
        detail = f"{r.status_code} {json.dumps(b, ensure_ascii=False)[:250]}"
        if ok and status == 400:
            errs = b.get("errors") or []
            ok = b.get("code") == "VALIDATION_ERROR" and any(
                (field is None or e.get("field") == field) and e.get("code") == "INVALID_FORMAT" for e in errs)
        check(cat, f"{label or ''}{method} {path} → {status}" + (f" field={field}" if field else ""), ok, detail)
        return r

    lax = ["1.0", "%202%20", "%2B2", "2_0", "02", "-1", "abc", "9223372036854775808", "1e2"]
    # 목록 API 쿼리
    for v in lax:
        expect(sup, "GET", f"/api/admin/members?page={v}", 400, "page")
    for v in ("1.0", "%2B2", "02", "-1"):
        expect(sup, "GET", f"/api/admin/members?size={v}", 400, "size")
        expect(sup, "GET", f"/api/admin/raw/stations?capacity_min={v}", 400, "capacity_min")
        expect(sup, "GET", f"/api/admin/raw/stations?capacity_max={v}", 400, "capacity_max")
        expect(sup, "GET", f"/api/admin/delegations?grantee_user_id={v}", 400, "grantee_user_id")
        expect(sup, "GET", f"/api/admin/requests?page={v}", 400, "page")
        expect(sup, "GET", f"/api/dashboard?top={v}", 400, "top")
    # 정상 입력
    expect(sup, "GET", "/api/admin/members?page=1&size=20", 200)
    expect(sup, "GET", "/api/admin/raw/stations?capacity_min=0&capacity_max=50", 200)
    expect(sup, "GET", "/api/admin/raw/stations?capacity_min=5", 200)
    expect(sup, "GET", f"/api/admin/delegations?grantee_user_id={sup_id}", 200)
    expect(sup, "GET", "/api/admin/requests?page=1", 200)
    # 범위 제약 유지
    expect(sup, "GET", "/api/admin/members?page=0", 400, None, "범위: ")
    expect(sup, "GET", "/api/admin/members?size=101", 400, None, "범위: ")
    # 경로 ID
    for v in ("1.0", "%2B1", "01", "-1", "1_0", "9223372036854775808"):
        expect(sup, "GET", f"/api/admin/members/{v}", 400, "member_id")
        expect(sup, "GET", f"/api/admin/members/{v}/logs", 400, "member_id")
        expect(sup, "GET", f"/api/admin/results/uploads/{v}", 400, "upload_id")
        expect(sup, "GET", f"/api/admin/requests/{v}", 400, "req_id")
        expect(usr, "GET", f"/api/my/requests/{v}", 400, "req_id")
        expect(sup, "DELETE", f"/api/admin/delegations/{v}", 400, "delegation_id")
    expect(sup, "GET", f"/api/admin/members/{sup_id}", 200)
    for p in ("/api/admin/members/9223372036854775807", "/api/admin/members/999999", "/api/admin/results/uploads/999999",
              "/api/admin/requests/999999", "/api/admin/delegations/999999"):
        expect(sup, "DELETE" if "delegations" in p else "GET", p, 404)
    expect(usr, "GET", "/api/my/requests/999999", 404)
    # 인증·권한 우선
    for p in ("/api/admin/members/1.0", "/api/admin/members?page=1.0", "/api/my/requests/-1",
              "/api/admin/raw/stations?capacity_min=-1"):
        expect(anon, "GET", p, 401, None, "비로그인: ")
    for p in ("/api/admin/members/1.0", "/api/admin/members?page=1.0", "/api/admin/raw/stations?capacity_min=-1"):
        expect(usr, "GET", p, 403, None, "권한없음: ")
    for c in (sup, usr, anon):
        c.close()


# ------------------------------------------------------------------ 브라우저 도우미
class NetPage(qb.Page):
    """qa_browser.Page + 네트워크 기록(요청 URL·응답 상태·401 본문 code)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.reqs: list[dict] = []
        self.by_id: dict[str, dict] = {}

    def _on_event(self, msg: dict):
        super()._on_event(msg)
        if msg.get("sessionId") != self.session:
            return
        m, p = msg["method"], msg.get("params", {})
        if m == "Network.requestWillBeSent":
            req = p.get("request", {})
            if "/api/" in req.get("url", "") and req.get("method") != "OPTIONS":
                d = {"id": p["requestId"], "url": req["url"], "method": req["method"], "status": None, "t": time.time()}
                self.reqs.append(d)
                self.by_id[p["requestId"]] = d
        elif m == "Network.responseReceived" and p.get("requestId") in self.by_id:
            self.by_id[p["requestId"]]["status"] = p["response"]["status"]

    async def body_code(self, d: dict) -> str | None:
        try:
            r = await self.cdp.send("Network.getResponseBody", {"requestId": d["id"]}, session=self.session)
            return json.loads(r.get("body") or "{}").get("code")
        except Exception:  # noqa: BLE001
            return None

    async def delete_auth_cookies(self) -> list[str]:
        for name in ("session_token", "refresh_token"):
            await self.cdp.send("Network.deleteCookies", {"name": name, "domain": "localhost"}, session=self.session)
            await self.cdp.send("Network.deleteCookies", {"name": name, "url": "http://localhost:8000/"},
                                session=self.session)
        r = await self.cdp.send("Network.getCookies", {"urls": ["http://localhost:8000/", "http://localhost:5173/"]},
                                session=self.session)
        return [c["name"] for c in r.get("cookies", [])]

    async def notice(self) -> str | None:
        return await self.js("(document.querySelector('.notice') || {}).innerText || null")

    async def login_here(self, acc: dict) -> bool:
        """현재 /login 화면(라우터 state 유지)에서 폼으로 로그인."""
        await self.wait("document.getElementById('login_id')")
        await self.set_value("#login_id", acc["login_id"])
        await self.set_value("#password", acc["password"])
        await self.click("button[type=submit]")
        return await self.wait("!location.pathname.startsWith('/login') && !!document.querySelector('#main-nav')", 15)


async def open_page(cdp, label: str, root: Path) -> NetPage:
    ctx = (await cdp.send("Target.createBrowserContext", {"disposeOnDetach": True}))["browserContextId"]
    tid = (await cdp.send("Target.createTarget", {"url": "about:blank", "browserContextId": ctx}))["targetId"]
    sid = (await cdp.send("Target.attachToTarget", {"targetId": tid, "flatten": True}))["sessionId"]
    dl = root / f"downloads_{label}"
    dl.mkdir(parents=True, exist_ok=True)
    page = NetPage(cdp, label, ctx, sid, dl)
    for m in ("Page.enable", "Runtime.enable", "Log.enable", "DOM.enable", "Network.enable"):
        await cdp.send(m, session=sid)
    await cdp.send("Emulation.setDeviceMetricsOverride",
                   {"width": 1366, "height": 900, "deviceScaleFactor": 1, "mobile": False}, session=sid)
    return page


def expire_tokens(user_id: int):
    qc.sql("UPDATE auth_tokens t JOIN auth_sessions s ON s.id=t.session_id SET t.expires_at = NOW() - INTERVAL 1 DAY "
           "WHERE s.user_id=:u AND t.revoked_at IS NULL AND s.revoked_at IS NULL", u=user_id)


async def trigger_me_save(p: NetPage) -> bool:
    """/me 에서 '수정' → (이미 열려 있으면 생략) → '저장'."""
    if not await p.js("!!document.querySelector('form button[type=submit]')"):
        if not await p.click("button", "수정"):
            return False
        await p.wait("!!document.querySelector('form button[type=submit]')", 5)
    return await p.click("form button[type=submit]", "저장")


async def expect_notice(p: NetPage, timeout: float = 10) -> tuple[bool, str]:
    ok = await p.wait(f"location.pathname === '/login' && (document.querySelector('.notice')||{{}}).innerText === {json.dumps(NOTICE)}", timeout)
    st = await p.js("JSON.stringify(history.state && history.state.usr)")
    return ok, f"path={await p.url()} notice={await p.notice()!r} usr={st}"


# ------------------------------------------------------------------ B 세션 만료 안내 (10.1)
async def b_session(cdp, root: Path, accs: dict, repeat: int):
    cat = "B 세션만료"
    adm = accs["ADMIN"]
    p = await open_page(cdp, "B_adm", root)

    # B1·B4(AUTH_REQUIRED) : /me 수정 → 쿠키 삭제 → 저장
    shown = 0
    for i in range(repeat):
        ok_login = await p.login(adm) if i == 0 else True
        if i == 0:
            check(cat, "B1 로그인", ok_login)
        await p.goto("/me", "내 정보")
        await p.click("button", "수정")
        await p.wait("!!document.querySelector('form button[type=submit]')", 5)
        left = await p.delete_auth_cookies()
        n0 = len(p.reqs)
        await p.click("form button[type=submit]", "저장")
        ok, det = await expect_notice(p)
        codes = [(d["method"], d["url"].split("8000")[-1], d["status"], await p.body_code(d)) for d in p.reqs[n0:]
                 if d["status"] == 401]
        if i == 0:
            check(cat, "B1 쿠키 삭제 확인", not [c for c in left if c in ("session_token", "refresh_token")], str(left))
            check(cat, "B1 저장 → /login .notice 안내 표시", ok, det + f" 401s={codes}")
            check(cat, "B1 history.state.usr 에 message 없음·from=/me",
                  '"message"' not in det and '"from":"/me"' in det, det)
        shown += ok
        print(f"  AUTH_REQUIRED #{i + 1}: {ok} 401s={codes}", flush=True)
        relog = await p.login_here(adm)
        back = await p.url()
        if i == 0:
            check(cat, "B1 재로그인 → /me 복귀", relog and back == "/me", back)
            check(cat, "B1 복귀 후 안내 없음", await p.notice() is None and NOTICE not in await p.text())
        if not relog:
            await p.login(adm)
    check(cat, f"B4 AUTH_REQUIRED 경로 {repeat}회 매번 안내", shown == repeat, f"{shown}/{repeat}")

    # B4 TOKEN_EXPIRED: DB 에서 해당 사용자 토큰 만료 시각을 과거로 → 저장
    shown = 0
    te_seen = 0
    for i in range(repeat):
        await p.goto("/me", "내 정보")
        await p.click("button", "수정")
        await p.wait("!!document.querySelector('form button[type=submit]')", 5)
        expire_tokens(adm["id"])
        n0 = len(p.reqs)
        await p.click("form button[type=submit]", "저장")
        ok, det = await expect_notice(p)
        codes = [(d["method"], d["url"].split("8000")[-1], d["status"], await p.body_code(d)) for d in p.reqs[n0:]
                 if d["status"] == 401]
        te = any(c[3] == "TOKEN_EXPIRED" for c in codes) and any(c[3] == "SESSION_EXPIRED" for c in codes)
        te_seen += te
        shown += ok
        print(f"  TOKEN_EXPIRED #{i + 1}: {ok} 401s={codes}", flush=True)
        if not ok:
            print(f"    {det}", flush=True)
        if not await p.login_here(adm):
            await p.login(adm)
    check(cat, f"B4 TOKEN_EXPIRED 경로 {repeat}회 매번 안내", shown == repeat, f"{shown}/{repeat}")
    check(cat, f"B4 TOKEN_EXPIRED→SESSION_EXPIRED 응답 관찰 {repeat}회", te_seen == repeat, f"{te_seen}/{repeat}")

    # B2 회원 목록 검색 화면(SUPER_ADMIN)
    s = await open_page(cdp, "B_sup", root)
    check(cat, "B2 SUPER_ADMIN 로그인", await s.login(accs["SUPER_ADMIN"]))
    await s.goto("/admin/members", "회원")
    await s.set_value("#m-q", "qb")
    await s.click("button[type=submit]", "검색")
    await s.wait("location.search.includes('q=qb')", 5)
    await s.idle()
    await s.set_value("#m-q", "QA")
    await s.set_value("#m-status", "ACTIVE")
    left = await s.delete_auth_cookies()
    await s.click("button[type=submit]", "검색")
    ok, det = await expect_notice(s)
    check(cat, "B2 검색 → /login .notice 안내 표시", ok, det + f" cookies={left}")
    want = json.loads(await s.js("JSON.stringify(history.state && history.state.usr)") or "{}").get("from")
    relog = await s.login_here(accs["SUPER_ADMIN"])
    back = await s.url()
    check(cat, "B2 재로그인 → 검색 조건 포함 원래 경로 복귀",
          relog and want and back == want and "q=QA" in back and "status=ACTIVE" in back, f"from={want} back={back}")

    # B3 다른 컨텍스트에서 비활성화 → 원래 컨텍스트 요청
    shown3 = 0
    for i in range(3):
        await p.goto("/me", "내 정보")
        await p.click("button", "수정")
        await p.wait("!!document.querySelector('form button[type=submit]')", 5)
        r = await s.api("PUT", f"/api/admin/members/{adm['id']}/status", {"status": "INACTIVE"})
        n0 = len(p.reqs)
        await p.click("form button[type=submit]", "저장")
        ok, det = await expect_notice(p)
        codes = [(d["method"], d["url"].split("8000")[-1], d["status"], await p.body_code(d)) for d in p.reqs[n0:]
                 if d["status"] == 401]
        print(f"  DEACTIVATED #{i + 1}: inactive={r and r['status']} {ok} 401s={codes}", flush=True)
        shown3 += ok and r and r["status"] == 200
        r2 = await s.api("PUT", f"/api/admin/members/{adm['id']}/status", {"status": "ACTIVE"})
        if not (r2 and r2["status"] == 200):
            print(f"    재활성 실패 {r2}", flush=True)
        if not await p.login_here(adm):
            await p.login(adm)
    check(cat, "B3 다른 컨텍스트 비활성화 후 요청 → 안내(3회)", shown3 == 3, f"{shown3}/3")

    # B5 안내 해제 조건
    # (a) 안내 → /signup → /login (SPA 링크 이동)
    await p.goto("/me", "내 정보")
    await p.click("button", "수정")
    await p.delete_auth_cookies()
    await p.click("form button[type=submit]", "저장")
    ok, det = await expect_notice(p)
    check(cat, "B5 사전: 안내 표시", ok, det)
    await p.click("a[href='/signup']")
    await p.wait("location.pathname === '/signup'", 5)
    on_signup = await p.notice()
    await p.click("a[href='/login']")
    await p.wait("location.pathname === '/login' && !!document.getElementById('login_id')", 5)
    await asyncio.sleep(0.5)
    n = await p.notice()
    check(cat, "B5a 안내 후 /signup → /login(링크) 안내 없음", await p.url() == "/login" and n is None,
          f"signup={on_signup!r} login={n!r} path={await p.url()}")
    # (b) 로그인 → 로그아웃 버튼 → /login 안내 없음
    await p.login_here(adm) or await p.login(adm)
    await p.click("header button", "로그아웃")
    await p.wait("location.pathname === '/login' && !!document.getElementById('login_id')", 10)
    await asyncio.sleep(0.5)
    n = await p.notice()
    check(cat, "B5b 로그아웃 → /login 안내 없음", await p.url() == "/login" and n is None, f"{n!r} {await p.url()}")
    # (b') 안내 표시 직후 재로그인 없이 바로 로그아웃 경로는 없음(로그인 화면) → 안내 상태에서 로그인 → 로그아웃
    await p.login(adm)
    await p.goto("/me", "내 정보")
    await p.click("button", "수정")
    await p.delete_auth_cookies()
    await p.click("form button[type=submit]", "저장")
    await expect_notice(p)
    await p.login_here(adm)
    await p.click("header button", "로그아웃")
    await p.wait("location.pathname === '/login' && !!document.getElementById('login_id')", 10)
    await asyncio.sleep(0.5)
    n = await p.notice()
    check(cat, "B5b' 안내→재로그인→로그아웃 → /login 안내 없음", n is None, repr(n))
    # (c) 비로그인 상태로 보호 화면 접근(전체 로드·SPA 이동)
    await p.goto("/me")
    await p.wait("location.pathname === '/login' && !!document.getElementById('login_id')", 10)
    await asyncio.sleep(0.5)
    n = await p.notice()
    check(cat, "B5c 비로그인 /me 직접 접근 → /login 안내 없음", await p.url() == "/login" and n is None, f"{n!r} {await p.url()}")
    await p.goto("/admin/members?q=x")
    await p.wait("location.pathname === '/login' && !!document.getElementById('login_id')", 10)
    await asyncio.sleep(0.5)
    n = await p.notice()
    check(cat, "B5c 비로그인 /admin/members 접근 → /login 안내 없음", n is None, repr(n))
    return [p, s]


# ------------------------------------------------------------------ C3 화면: 별도 데이터 관리 용량 입력
async def c3_raw_screen(cdp, root: Path, accs: dict):
    cat = "C3 화면용량"
    p = await open_page(cdp, "C3_sup", root)
    check(cat, "SUPER_ADMIN 로그인", await p.login(accs["SUPER_ADMIN"]))
    await p.goto("/admin/raw?tab=stations", "별도 데이터 관리")
    await p.idle(800)
    for key in ("capacity_min", "capacity_max"):
        for v in ("-1", "05", "1.0", " 2", "+2"):
            sel = f"#raw-stations-{key}"
            await p.set_value(sel, v)
            n0 = len(p.reqs)
            await p.click("button[type=submit]", "조회")
            await asyncio.sleep(1.0)
            err = await p.js(f"(document.getElementById('raw-stations-{key}-err')||{{}}).innerText || null")
            sent = [d["url"] for d in p.reqs[n0:] if "/api/admin/raw/stations" in d["url"]]
            check(cat, f"{key}={v!r} → 화면 안내·요청 없음", err == INT_MSG and not sent, f"err={err!r} sent={sent}")
            await p.set_value(sel, "")
    await p.set_value("#raw-stations-capacity_min", "5")
    n0 = len(p.reqs)
    await p.click("button[type=submit]", "조회")
    await p.wait("location.search.includes('capacity_min=5')", 5)
    await p.idle(800)
    sent = [(d["url"].split("8000")[-1], d["status"]) for d in p.reqs[n0:] if "/api/admin/raw/stations" in d["url"]]
    err = await p.js("(document.getElementById('raw-stations-capacity_min-err')||{}).innerText || null")
    txt = await p.text()
    check(cat, "capacity_min=5 → 요청 200·오류 없음",
          bool(sent) and all(st == 200 for _u, st in sent) and any("capacity_min=5" in u for u, _ in sent) and err is None,
          f"{sent} err={err!r}")
    check(cat, "capacity_min=5 → 결과 표시", "조회" in txt and "건" in txt and "올바르지 않습니다" not in txt)
    return p


# ------------------------------------------------------------------ 실행
async def browser_part(args, accs, tmp):
    exe = qb.find_browser(args.browser)
    profile = tmp / "profile"
    cmd = [exe, "--headless=new", "--remote-debugging-port=9222", f"--user-data-dir={profile}", "--no-first-run",
           "--no-default-browser-check", "--disable-extensions", "--window-size=1366,900", "about:blank"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pages: list = []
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
            for name, fn in (("B", lambda: b_session(cdp, tmp, accs, args.repeat)),
                             ("C3screen", lambda: c3_raw_screen(cdp, tmp, accs))):
                try:
                    r = await fn()
                    pages.extend(r if isinstance(r, list) else [r])
                except Exception as exc:  # noqa: BLE001
                    check(f"실행({name})", "단계 실행 중 예외", False, repr(exc)[:300])
            total = 0
            for pg in pages:
                for e in pg.console_errors:
                    print(f"  [{pg.label}] {e}")
                total += len(pg.console_errors)
                s5 = [d for d in pg.reqs if (d["status"] or 0) >= 500]
                check("브라우저 공통", f"{pg.label} 5xx 응답 0건", not s5, str(s5[:3]))
            check("브라우저 공통", "콘솔 오류(console.error·예외) 0건", total == 0, f"{total}건")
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--browser")
    ap.add_argument("--repeat", type=int, default=5)
    ap.add_argument("--no-reset", action="store_true")
    ap.add_argument("--only", choices=["api", "browser"], default=None)
    args = ap.parse_args()
    qc.test_db_url()
    for port in (8000, 5173):
        if not qc.port_open(port):
            raise SystemExit(f":{port} 서버가 없습니다.")
    if not args.no_reset:
        print("테스트 DB 초기화·원본 대여소 적재…", flush=True)
        qc.reset_test_db()
    accs = qc.create_accounts("t6")
    tmp = Path(tempfile.mkdtemp(prefix="qa_t6_"))
    if args.only in (None, "api"):
        for name, fn in (("C1", lambda: c1_revoke(accs)), ("C2", lambda: c2_station_case(accs, tmp)),
                         ("C3", lambda: c3_int_params(accs))):
            try:
                fn()
            except Exception as exc:  # noqa: BLE001
                check(f"실행({name})", "단계 실행 중 예외", False, repr(exc)[:300])
    if args.only in (None, "browser"):
        if qc.port_open(9222):
            raise SystemExit("9222 포트가 사용 중입니다.")
        asyncio.run(browser_part(args, accs, tmp))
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


if __name__ == "__main__":
    sys.exit(main())
