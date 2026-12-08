"""Two accounts must never see or touch each other's data. Usage: run_isolation_test.py AUTH_URL
Server must run with accounts on and tests.mock_adapter (so retrieval from Chroma is real)."""
import http.cookiejar, json, sys, time, urllib.request, urllib.error, uuid

BASE = sys.argv[1].rstrip("/")
res = []
def check(n, ok, extra=""):
    res.append(ok); print(("PASS " if ok else "FAIL ") + n, extra if not ok else "")

class C:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
    def req(self, method, path, body=None, raw=None, ctype="application/json"):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        r = urllib.request.Request(BASE + path, data=data, method=method, headers={"Content-Type": ctype} if data else {})
        try:
            with self.op.open(r) as x:
                return x.status, json.loads(x.read() or b"null")
        except urllib.error.HTTPError as e:
            return e.code, None
    def upload(self, name, text):
        b = "----x" + uuid.uuid4().hex
        body = (f"--{b}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\nContent-Type: text/plain\r\n\r\n{text}\r\n--{b}--\r\n").encode()
        return self.req("POST", "/api/kb/upload", raw=body, ctype=f"multipart/form-data; boundary={b}")

def wait_ready(*clients, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        if all(d["st"] != "processing" for c in clients for d in c.req("GET", "/api/state")[1]["kb"]):
            return
        time.sleep(0.5)

tag = uuid.uuid4().hex[:6]
A, B, anon = C(), C(), C()
check("A registers", A.req("POST", "/api/register", {"name": "Alice", "email": f"a{tag}@x.com", "password": "password-a1"})[0] == 200)
check("B registers", B.req("POST", "/api/register", {"name": "Bob", "email": f"b{tag}@x.com", "password": "password-b1"})[0] == 200)

# KB
check("A uploads a document", A.upload("alice_secret.txt", "The alice vault code is pineapple seven. Alice refunds take nine days.")[0] == 200)
check("B uploads a document", B.upload("bob_notes.txt", "Bob shipping takes three weeks to Mars. Bob returns need a receipt.")[0] == 200)
wait_ready(A, B)
sa, A_state = A.req("GET", "/api/state"); sb, B_state = B.req("GET", "/api/state")
check("A sees only its own document", [d["n"] for d in A_state["kb"]] == ["alice_secret.txt"], A_state["kb"])
check("B sees only its own document", [d["n"] for d in B_state["kb"]] == ["bob_notes.txt"], B_state["kb"])
check("KB document counts are per user", A_state["kpi"]["docs"] == 1 and B_state["kpi"]["docs"] == 1)

# retrieval filtering
s, r = A.req("POST", "/api/chat", {"question": "vault code pineapple", "lang": "en"})
docsA = {x["doc"] for x in r["sources"]}
check("A retrieval only returns A's documents", docsA == {"alice_secret.txt"}, docsA)
cidA = r["conversation_id"]
s, r = B.req("POST", "/api/chat", {"question": "vault code pineapple", "lang": "en"})
docsB = {x["doc"] for x in r["sources"]}
check("B asking about A's content never retrieves A's chunks", "alice_secret.txt" not in docsB and "pineapple" not in json.dumps(r), docsB)
cidB = r["conversation_id"]

# conversations
check("A sees only its conversations", [c["id"] for c in A.req("GET", "/api/state")[1]["conversations"]] == [cidA])
check("B sees only its conversations", [c["id"] for c in B.req("GET", "/api/state")[1]["conversations"]] == [cidB])
check("B cannot read A's conversation", B.req("GET", f"/api/conversations/{cidA}")[0] == 404)
check("B cannot delete A's conversation", B.req("DELETE", f"/api/conversations/{cidA}")[0] == 404 and A.req("GET", f"/api/conversations/{cidA}")[0] == 200)
check("B cannot post into A's conversation", B.req("POST", "/api/chat", {"question": "hi", "lang": "en", "conversation_id": cidA})[0] == 404)
check("A's conversation is unchanged after B's attempts", len(A.req("GET", f"/api/conversations/{cidA}")[1]["messages"]) == 2)

# analytics
sa = A.req("GET", "/api/state")[1]; sb = B.req("GET", "/api/state")[1]
check("analytics are per user", sa["kpi"]["convs"] == 1 and sa["kpi"]["msgs"] == 1 and sb["kpi"]["convs"] == 1 and sb["kpi"]["msgs"] == 1 and sum(sa["daily"]) == 1)
check("FAQ shows only own questions", all("pineapple" in f["en"] for f in sa["faq"]))

# KB delete
check("B deleting A's file name does not remove A's file", B.req("DELETE", "/api/kb/alice_secret.txt")[0] == 200 and [d["n"] for d in A.req("GET", "/api/state")[1]["kb"]] == ["alice_secret.txt"])
s, r = A.req("POST", "/api/chat", {"question": "vault code pineapple", "lang": "en"})
check("A's chunks survive B's delete attempt", {x["doc"] for x in r["sources"]} == {"alice_secret.txt"})
check("same file name for both users stays separate", A.upload("shared.txt", "alpha only alice")[0] == 200 and B.upload("shared.txt", "beta only bob")[0] == 200)
wait_ready(A, B)
s, r = A.req("POST", "/api/chat", {"question": "alpha only", "lang": "en"})
check("same-name file: A retrieves only A's content", all("beta" not in x["excerpt"] for x in r["sources"]) and any("alpha" in x["excerpt"] for x in r["sources"]))
check("A deletes own file", A.req("DELETE", "/api/kb/shared.txt")[0] == 200)
s, r = B.req("POST", "/api/chat", {"question": "beta only", "lang": "en"})
check("deleting A's same-name file leaves B's chunks", any("beta" in x["excerpt"] for x in r["sources"]))
s, r = A.req("POST", "/api/chat", {"question": "alpha only", "lang": "en"})
check("A's deleted chunks are gone from retrieval", all("alpha" not in x["excerpt"] for x in r["sources"]))

# no session
check("no session: every data route returns 401", all(anon.req(m, p)[0] == 401 for m, p in [("GET", "/api/state"), ("GET", f"/api/conversations/{cidA}"), ("DELETE", f"/api/conversations/{cidA}"), ("DELETE", "/api/kb/alice_secret.txt"), ("POST", "/api/chat")]))
check("forged cookie rejected", (lambda: (setattr(anon.jar, "_x", 1), anon.op.addheaders.append(("Cookie", "vyra_session=1.9999999999.deadbeef")), anon.req("GET", "/api/state")[0])[2])() == 401)

fails = [i for i, ok in enumerate(res) if not ok]
print(f"\n{len(res)-len(fails)}/{len(res)} passed"); sys.exit(1 if fails else 0)
