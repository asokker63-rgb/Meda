import json, os, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = os.environ.get("BOT_TOKEN", "")
KEY = os.environ.get("GEMINI_KEY", "")
MODEL = os.environ.get("MODEL", "gemini-3.5-flash-lite")
PORT = int(os.environ.get("PORT", "8080"))
OK = {int(x) for x in os.environ.get("ALLOWED_IDS", "").replace(" ", "").split(",") if x.isdigit()}

TG = "https://api.telegram.org/bot" + TOKEN
AI = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
PERSONA = ("اسمك ميدا، بنت مصرية دمها خفيف، بتتكلم مصري عامي زي أصحابها. ردودك قصيرة، سطرين أو تلاتة، "
           "من غير فصحى متكلفة ومن غير إيموجي كتير. بتساعد في المذاكرة والكلام اليومي، ولو مش عارفة حاجة "
           "بتقولي مش عارفة. ولو حد طلب منك حاجة مؤذية بترفضي بهدوء.")
MEM, LOCK = {}, threading.Lock()


def call(url, payload, headers=None, timeout=30):
    req = urllib.request.Request(url, json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def tg(method, payload, timeout=30):
    try:
        return call(TG + "/" + method, payload, timeout=timeout)
    except Exception as e:
        print("tg", method, repr(e), flush=True)


def send(chat_id, text):
    tg("sendMessage", {"chat_id": chat_id, "text": text[:4000]})


def reply(chat_id, text):
    with LOCK:
        hist = list(MEM.get(chat_id, []))
    msgs = [{"role": "system", "content": PERSONA}] + hist + [{"role": "user", "content": text}]
    try:
        data = call(AI, {"model": MODEL, "messages": msgs}, {"Authorization": "Bearer " + KEY}, 90)
        out = (data["choices"][0]["message"].get("content") or "").strip() or "مش فاهمة، تقصد إيه؟"
    except urllib.error.HTTPError as e:
        print("ai", e.code, e.read().decode("utf-8", "replace")[:200], flush=True)
        out = "ميدا تعبت شوية 😅 استنى دقيقة وجرب تاني." if e.code == 429 else "في مشكلة عندي دلوقتي."
    except Exception as e:
        print("ai", repr(e), flush=True)
        out = "مش قادرة أرد دلوقتي، جرب تاني."
    with LOCK:
        h = MEM.setdefault(chat_id, [])
        h += [{"role": "user", "content": text}, {"role": "assistant", "content": out}]
        del h[:-12]
    return out


def handle(u):
    m = u.get("message") or {}
    chat = (m.get("chat") or {}).get("id")
    who = (m.get("from") or {}).get("id")
    text = (m.get("text") or "").strip()
    if not chat:
        return
    if not OK:
        send(chat, "لسه بيتظبط. الآي دي بتاعك: " + str(who))
    elif who not in OK:
        send(chat, "البوت ده خاص بأحمد وأصحابه بس 🙏")
    elif text.startswith("/start"):
        send(chat, "أهلاً بيك، أنا ميدا 🤍")
    elif not text:
        send(chat, "ميدا بتقرا الكلام المكتوب بس 😅")
    else:
        tg("sendChatAction", {"chat_id": chat, "action": "typing"})
        send(chat, reply(chat, text))


def poll():
    off = 0
    while True:
        d = tg("getUpdates", {"offset": off, "timeout": 25}, 40)
        if not d or not d.get("ok"):
            time.sleep(3)
            continue
        for u in d.get("result", []):
            off = u.get("update_id", off) + 1
            try:
                handle(u)
            except Exception as e:
                print("handle", repr(e), flush=True)


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    threading.Thread(target=poll, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
