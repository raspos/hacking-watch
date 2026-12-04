"""Hacking워치 관리자 도구(로컬 전용).

  python -X utf8 admin/serve.py            → http://127.0.0.1:8892/?token=<실행 때 출력되는 일회용 토큰>

인증: 127.0.0.1 에만 열리고, 실행할 때마다 새로 만든 토큰이 있어야 API 를 쓸 수 있다.
공개 저장소에는 비밀값이 없다(토큰은 메모리에만 존재). 수정 결과는 data/*.json 에 저장되고
git commit·push 는 사람이 직접 한다(또는 '빌드' 버튼 뒤 커밋).
"""
from __future__ import annotations

import datetime as dt
import http.server
import json
import pathlib
import secrets
import subprocess
import sys
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from common import ATTACK_TYPES, DATA, SECTORS, now_kst, read_json, write_json  # noqa: E402

TOKEN = secrets.token_urlsafe(18)
PORT = 8892
VERIFS = ["공식 확인", "복수 출처 확인", "단일 출처 보도", "확인 중"]
STATUSES = ["조사 중", "피해 확인", "복구 완료", "제재 확정", "종결"]


def db():
    return read_json(DATA / "incidents.json")


def save(d):
    d["updated"] = now_kst().date().isoformat()
    write_json(DATA / "incidents.json", d)


def find(d, iid):
    for i in d["incidents"]:
        if i["id"] == iid:
            return i
    raise KeyError(iid)


def next_id(d, year):
    n = [int(i["id"].split("-")[-1]) for i in d["incidents"] if i["id"].startswith(f"HW-{year}-")]
    return f"HW-{year}-{(max(n) + 1 if n else 1):03d}"


def run(cmd):
    p = subprocess.run([sys.executable, "-X", "utf8", *cmd], cwd=ROOT, capture_output=True, text=True, timeout=900)
    return {"code": p.returncode, "out": (p.stdout + p.stderr)[-4000:]}


def api(path, body):
    d = db()
    if path == "/api/state":
        return {"db": d, "candidates": read_json(DATA / "candidates.json", {"items": []}),
                "runs": read_json(DATA / "runlog.json", {"runs": []})["runs"][:30],
                "enums": {"sectors": SECTORS, "attack": ATTACK_TYPES, "verifs": VERIFS, "statuses": STATUSES}}
    if path == "/api/save_incident":  # 신규 또는 수정(전체 객체)
        inc = body["incident"]
        if not inc.get("id"):
            inc["id"] = next_id(d, (inc.get("dates", {}).get("disclosed") or now_kst().date().isoformat())[:4])
            d["incidents"].append(inc)
        else:
            idx = next(n for n, i in enumerate(d["incidents"]) if i["id"] == inc["id"])
            d["incidents"][idx] = inc
        inc["last_checked"] = now_kst().date().isoformat()
        save(d)
        return {"ok": True, "id": inc["id"]}
    if path == "/api/add_damage":  # 피해 규모 변경: 이력에 추가(덮어쓰지 않음)
        inc = find(d, body["id"])
        key = body["key"]
        slot = inc["damage"].get(key) or {"current": None, "history": []}
        slot["history"].append({"date": body["date"], "value": int(body["value"]), "kind": body["kind"], "note": body.get("note", ""),
                                **({"approx": True} if body.get("approx") else {}),
                                **({"source": body["source"]} if body.get("source") else {})})
        slot["current"] = int(body["value"])
        inc["damage"][key] = slot
        save(d)
        return {"ok": True}
    if path == "/api/add_source":
        inc = find(d, body["id"])
        inc["sources"].append({k: body[k] for k in ("title", "outlet", "url", "date")})
        save(d)
        return {"ok": True}
    if path == "/api/set_verification":
        inc = find(d, body["id"])
        inc["verification"] = body["verification"]
        if body.get("status"):
            inc["status"] = body["status"]
        save(d)
        return {"ok": True}
    if path == "/api/merge":  # b 를 a 에 병합: 출처·당국조치 합치고 b 는 숨김 처리(기록은 남김)
        a, b = find(d, body["into"]), find(d, body["from"])
        seen = {s["url"] for s in a["sources"]}
        a["sources"] += [s for s in b["sources"] if s["url"] not in seen]
        a["authority"] += [x for x in b.get("authority", []) if x not in a["authority"]]
        b["hidden"] = True
        b["merged_into"] = a["id"]
        save(d)
        return {"ok": True}
    if path == "/api/candidate":  # 검토 대기 처리
        store = read_json(DATA / "candidates.json", {"items": []})
        for c in store["items"]:
            if c["key"] == body["key"]:
                c["status"] = body["status"]  # accepted / rejected
                c["decided"] = now_kst().isoformat(timespec="minutes")
        write_json(DATA / "candidates.json", store)
        return {"ok": True}
    if path == "/api/link_article":  # 기사 ↔ 사고 수동 연결(빈 문자열 = 연결 해제)
        news = read_json(DATA / "news.json")
        for a in news["articles"]:
            if a["id"] == body["article"]:
                a["manual_incident"] = body.get("incident", "")
        write_json(DATA / "news.json", news)
        return {"ok": True}
    if path == "/api/run":
        what = body.get("what")
        if what == "collect":
            return run(["pipeline/collect.py"]) | {"next": run(["pipeline/link.py"])["out"]}
        if what == "build":
            return run(["pipeline/link.py"]) | {"build": run(["pipeline/build.py"])["out"]}
        if what == "test":
            return run(["-m", "unittest", "discover", "-s", "tests", "-q"])
    raise KeyError(path)


class H(http.server.BaseHTTPRequestHandler):
    def _ok(self, ctype, data, code=200):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(data)

    def _auth(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        return secrets.compare_digest(self.headers.get("X-Admin-Token", "") or (q.get("token") or [""])[0], TOKEN)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path).path
        if not self._auth():
            return self._ok("text/plain; charset=utf-8", "토큰이 필요합니다. 터미널에 출력된 주소로 여세요.".encode(), 401)
        if u == "/":
            return self._ok("text/html; charset=utf-8", (ROOT / "admin" / "index.html").read_bytes())
        if u in ("/download/incidents.csv", "/download/incidents.json"):
            p = ROOT / "site" / "downloads" / u.split("/")[-1]
            return self._ok("text/csv; charset=utf-8" if u.endswith("csv") else "application/json", p.read_bytes())
        self._ok("text/plain", b"not found", 404)

    def do_POST(self):
        if not self._auth() or self.headers.get("Origin", f"http://127.0.0.1:{PORT}") not in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
            return self._ok("application/json", b'{"error":"unauthorized"}', 401)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        try:
            out = api(urllib.parse.urlparse(self.path).path, body)
            self._ok("application/json; charset=utf-8", json.dumps(out, ensure_ascii=False).encode())
        except Exception as e:  # 관리자 화면에 오류 그대로 표시
            self._ok("application/json; charset=utf-8", json.dumps({"error": repr(e)}, ensure_ascii=False).encode(), 400)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"Hacking워치 관리자: http://127.0.0.1:{PORT}/?token={TOKEN}")
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
