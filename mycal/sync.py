"""Firebase(Firestore) 동기화. 표준 라이브러리만 써서 PC와 폰이 같은 파일을 쓴다.

바뀐 일정만 올리고, 지난번 이후에 바뀐 것만 받는다. 양쪽에서 같은 일정을 고쳤으면 나중에 고친 쪽이 남는다.
"""
import base64
import hashlib
import json
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

HOST = "https://firestore.googleapis.com/v1"
SCOPE = "https://www.googleapis.com/auth/datastore"
BATCH, PAGE = 200, 300


class SyncError(Exception):
    """사용자에게 그대로 보여줘도 되는 설명."""

    def __init__(self, text, offline=False):
        super().__init__(text)
        self.offline = offline


# ── 서비스 계정 키로 서명 (RS256) ──
def _der(data, i):
    tag, size, i = data[i], data[i + 1], i + 2
    if size & 0x80:
        n = size & 0x7F
        size, i = int.from_bytes(data[i:i + n], "big"), i + n
    return tag, data[i:i + size], i + size


def _children(data):
    i, out = 0, []
    while i < len(data):
        tag, body, i = _der(data, i)
        out.append((tag, body))
    return out


def load_private_key(pem):
    raw = base64.b64decode("".join(l for l in pem.strip().splitlines() if "-----" not in l))
    parts = _children(_der(raw, 0)[1])
    if parts[1][0] == 0x30:  # PKCS#8 껍데기를 벗긴다
        parts = _children(_der(parts[2][1], 0)[1])
    return [int.from_bytes(b, "big") for _, b in parts[1:9]]  # n e d p q dp dq qi


def sign(key, message):
    n, _, _, p, q, dp, dq, qi = key
    size = (n.bit_length() + 7) // 8
    info = bytes.fromhex("3031300d060960864801650304020105000420") + hashlib.sha256(message).digest()
    m = int.from_bytes(b"\x00\x01" + b"\xff" * (size - len(info) - 3) + b"\x00" + info, "big")
    a, b = pow(m, dp, p), pow(m, dq, q)
    return (b + q * ((qi * (a - b)) % p)).to_bytes(size, "big")


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def read_key(path):
    try:
        with open(path, encoding="utf-8") as f:
            key = json.load(f)
        if key.get("type") != "service_account":
            raise ValueError
        load_private_key(key["private_key"])
        key["project_id"], key["client_email"]
        return key
    except OSError:
        raise SyncError("키 파일을 열 수 없습니다.")
    except Exception:
        raise SyncError("서비스 계정 키 파일이 아닙니다. Firebase의 '새 비공개 키 생성'으로 받은 .json 파일을 골라주세요.")


# ── Firestore 값 ──
def _pack(row):
    return {"date": {"stringValue": row["date"]}, "name": {"stringValue": row["name"]},
            "time": {"stringValue": row["time"]}, "cat": {"integerValue": str(row["cat"])},
            "created": {"doubleValue": row["created"]}, "updated": {"doubleValue": row["updated"]},
            "deleted": {"booleanValue": bool(row["deleted"])}}


def _unpack(doc):
    f = doc["fields"]

    def value(k, default):
        v = f.get(k) or {}
        return next(iter(v.values()), default)

    return {"id": doc["name"].rsplit("/", 1)[1], "date": value("date", ""), "name": value("name", ""),
            "time": value("time", ""), "cat": int(value("cat", -1)), "created": float(value("created", 0)),
            "updated": float(value("updated", 0)), "deleted": int(bool(value("deleted", False)))}


class Client:
    def __init__(self, key, host=HOST):
        self.key, self.host = key, host
        self.private = load_private_key(key["private_key"])
        self.token, self.until, self.root = None, 0, None
        try:
            import certifi
            self.tls = ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            self.tls = ssl.create_default_context()

    def _open(self, request):
        try:
            with urllib.request.urlopen(request, timeout=25, context=self.tls) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise self._explain(e.code, e.read().decode("utf-8", "replace"))
        except (urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError, ssl.SSLError) as e:
            raise SyncError("인터넷에 연결되지 않았습니다. 연결되면 자동으로 이어집니다.", offline=True) from e

    @staticmethod
    def _explain(code, body):
        low = body.lower()
        if "invalid_grant" in low and ("iat" in low or "exp" in low or "timeframe" in low):
            text = "이 기기의 시계가 맞지 않아 로그인하지 못했습니다. 날짜와 시간을 자동으로 맞춰주세요."
        elif "invalid_grant" in low or "invalid_client" in low or code == 401:
            text = "키가 지워졌거나 더 이상 쓸 수 없습니다. Firebase에서 새 키를 받아주세요."
        elif "has not been used" in low or "service_disabled" in low or "is disabled" in low:
            text = "Firestore가 아직 켜지지 않았습니다. 방금 만드셨다면 몇 분 뒤에 다시 해주세요."
        elif "datastore mode" in low:
            text = "데이터베이스가 다른 방식(Datastore 모드)으로 만들어졌습니다. Native 모드로 만들어야 합니다."
        elif code == 429 or "resource_exhausted" in low:
            text = "오늘 무료 사용량을 다 썼습니다. 내일 자동으로 이어집니다."
        elif code == 403:
            text = "이 키에 데이터베이스를 쓸 권한이 없습니다."
        elif code == 404:
            text = "이 프로젝트에서 Firestore 데이터베이스를 찾지 못했습니다."
        else:
            text = f"Firebase가 오류를 돌려줬습니다. (번호 {code})"
        error = SyncError(text, offline=code >= 500)
        error.detail = body[:600]
        return error

    def _login(self):
        if self.token and time.time() < self.until - 120:
            return
        now, uri = int(time.time()), self.key.get("token_uri", "https://oauth2.googleapis.com/token")
        head = _b64(b'{"alg":"RS256","typ":"JWT"}')
        claim = _b64(json.dumps({"iss": self.key["client_email"], "scope": SCOPE, "aud": uri, "iat": now,
                                 "exp": now + 3600}).encode())
        jwt = head + b"." + claim
        jwt += b"." + _b64(sign(self.private, jwt))
        form = urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                                       "assertion": jwt.decode()}).encode()
        got = self._open(urllib.request.Request(uri, form))
        self.token, self.until = got["access_token"], now + int(got.get("expires_in", 3600))

    def call(self, path, body=None):
        self._login()
        request = urllib.request.Request(f"{self.host}/{path}", json.dumps(body).encode() if body is not None else None,
                                         {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        return self._open(request)

    def connect(self):
        """쓸 데이터베이스를 찾는다. 이름을 따로 붙여 만들었어도 찾아낸다."""
        if self.root:
            return self.root
        base = f"projects/{self.key['project_id']}/databases"
        names = [d["name"] for d in self.call(base).get("databases", []) if d.get("type") != "DATASTORE_MODE"]
        if not names:
            raise SyncError("이 프로젝트에서 Firestore 데이터베이스를 찾지 못했습니다.")
        self.root = f"{base}/(default)" if any(n.endswith("/(default)") for n in names) else \
            f"{base}/{names[0].rsplit('/', 1)[1]}"
        return self.root

    def push(self, rows):
        docs = f"{self.connect()}/documents"
        for i in range(0, len(rows), BATCH):
            self.call(f"{docs}:commit", {"writes": [
                {"update": {"name": f"{docs}/events/{r['id']}", "fields": _pack(r)},
                 "updateTransforms": [{"fieldPath": "at", "setToServerValue": "REQUEST_TIME"}]}
                for r in rows[i:i + BATCH]]})

    def pull(self, cursor):
        """cursor([서버시각, 문서이름]) 뒤에 바뀐 것을 모두 받는다. (일정들, 새 cursor)를 돌려준다."""
        docs, rows = f"{self.connect()}/documents", []
        while True:
            query = {"from": [{"collectionId": "events"}], "limit": PAGE,
                     "orderBy": [{"field": {"fieldPath": "at"}}, {"field": {"fieldPath": "__name__"}}]}
            if cursor:
                query["startAt"] = {"before": False, "values": [{"timestampValue": cursor[0]},
                                                                {"referenceValue": cursor[1]}]}
            got = [r["document"] for r in self.call(f"{docs}:runQuery", {"structuredQuery": query}) if "document" in r]
            rows += [_unpack(d) for d in got]
            if got:
                cursor = [got[-1]["fields"]["at"]["timestampValue"], got[-1]["name"]]
            if len(got) < PAGE:
                return rows, cursor


def exchange(client, dirty, cursor):
    """한 번의 동기화(네트워크 부분). 먼저 받고, 서버 것이 더 새로운 일정은 빼고 올린다."""
    remote, cursor = client.pull(cursor)
    newer = {r["id"]: r["updated"] for r in remote}
    send = [r for r in dirty if newer.get(r["id"], -1) < r["updated"]]
    client.push(send)
    return remote, send, cursor
