"""Telegram bot (runs inside GitHub Actions every ~2 minutes, triggered by cron-job.org).

You send: the script (text or .txt), the plan (.json file, or pasted text that starts with {), and your voice
(.mp3 / .wav / .m4a / .ogg or a Telegram voice message), in any order. When all three are here the bot starts the render.
Commands: /start  /durum  /sifirla
State lives in state.json on the `state` branch (no server needed).
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

TOKEN = os.environ["TELEGRAM_TOKEN"]
API = "https://api.telegram.org/bot%s/" % TOKEN
FILE = "https://api.telegram.org/file/bot%s/" % TOKEN
STATE = "state.json"
VOICE_EXT = (".mp3", ".wav", ".m4a", ".ogg", ".oga", ".aac", ".opus")


def call(method, **kw):
    data = urllib.parse.urlencode({k: v for k, v in kw.items() if v is not None}).encode()
    with urllib.request.urlopen(urllib.request.Request(API + method, data=data), timeout=60) as r:
        return json.load(r)


def say(chat, text):
    call("sendMessage", chat_id=chat, text=text, disable_web_page_preview="true")


def download(file_id, dest):
    info = call("getFile", file_id=file_id)["result"]
    urllib.request.urlretrieve(FILE + info["file_path"], dest)
    return info["file_path"]


def load():
    if os.path.exists(STATE):
        return json.load(open(STATE, encoding="utf8"))
    return dict(offset=0, chat=None, pend={})


def save(st):
    json.dump(st, open(STATE, "w", encoding="utf8"), ensure_ascii=False, indent=1)


def checklist(p):
    return ("Elimde şunlar var:\n%s Senaryo (yazı)\n%s Plan (.json)\n%s Seslendirme (ses dosyası)" % (
        "✅" if p.get("script") else "❌", "✅" if p.get("plan") else "❌", "✅" if p.get("voice") else "❌"))


def main():
    st = load()
    ups = call("getUpdates", offset=st["offset"], timeout=0)["result"]
    touched = False
    chat = st.get("chat")
    for u in ups:
        st["offset"] = u["update_id"] + 1
        m = u.get("message") or u.get("edited_message")
        if not m:
            continue
        cid = m["chat"]["id"]
        if chat is None:
            chat = st["chat"] = cid                     # the first person who writes owns the bot
        if cid != chat:
            continue
        p = st["pend"]
        text = (m.get("text") or "").strip()
        if text.startswith("/start"):
            say(chat, "Merhaba! Bana sırayla şunları gönder (sırası fark etmez):\n1) Senaryo (yazı olarak ya da .txt)\n"
                      "2) Plan dosyası (.json)\n3) Kendi seslendirmen (ses dosyası)\n\nHepsi gelince videoyu "
                      "kendim başlatırım. /durum = ne eksik, /sifirla = baştan başla.")
            continue
        if text.startswith("/durum"):
            say(chat, checklist(p) + ("\n\nSon video: " + st["last"] if st.get("last") else ""))
            continue
        if text.startswith("/sifirla"):
            st["pend"] = {}
            say(chat, "Sıfırlandı. Baştan gönderebilirsin.")
            continue
        os.makedirs("incoming", exist_ok=True)
        doc = m.get("document")
        aud = m.get("audio") or m.get("voice")
        try:
            if aud or (doc and doc.get("file_name", "").lower().endswith(VOICE_EXT)):
                f = aud or doc
                name = (doc or {}).get("file_name") or "voice.ogg"
                ext = os.path.splitext(name)[1].lower() or ".ogg"
                dest = "incoming/voice" + ext
                download(f["file_id"], dest)
                p["voice"] = dest
                touched = True
            elif doc and doc.get("file_name", "").lower().endswith(".json"):
                download(doc["file_id"], "incoming/plan.json")
                json.load(open("incoming/plan.json", encoding="utf8"))
                p["plan"] = "incoming/plan.json"
                touched = True
            elif doc and doc.get("file_name", "").lower().endswith(".txt"):
                download(doc["file_id"], "incoming/script.txt")
                p["script"] = "incoming/script.txt"
                touched = True
            elif text.startswith("{"):
                json.loads(text)
                open("incoming/plan.json", "w", encoding="utf8").write(text)
                p["plan"] = "incoming/plan.json"
                touched = True
            elif text:
                open("incoming/script.txt", "w", encoding="utf8").write(text)
                p["script"] = "incoming/script.txt"
                touched = True
        except Exception as e:
            say(chat, "Bu dosyayı okuyamadım: %s" % str(e)[:200])
    if touched and chat:
        p = st["pend"]
        if p.get("script") and p.get("plan") and p.get("voice"):
            job = time.strftime("v%Y%m%d-%H%M%S")
            jd = os.path.join("jobs", job)
            os.makedirs(jd, exist_ok=True)
            os.replace(p["voice"], os.path.join(jd, "voice" + os.path.splitext(p["voice"])[1]))
            os.replace(p["plan"], os.path.join(jd, "plan.json"))
            os.replace(p["script"], os.path.join(jd, "script.txt"))
            st["pend"] = {}
            st["last"] = job + " (render sürüyor)"
            save(st)
            sh = subprocess.run(["bash", "ci/start_render.sh", job, str(chat)], capture_output=True, text=True)
            if sh.returncode != 0:
                say(chat, "Render başlatılamadı: " + (sh.stderr or sh.stdout)[-300:])
            else:
                say(chat, "Hepsi tamam ✅ Video yapımı başladı (%s). İlerlemeyi buradan yazacağım: %%0, %%25, %%50, %%75, %%100." % job)
            return
        say(chat, checklist(p))
    save(st)


if __name__ == "__main__":
    main()
