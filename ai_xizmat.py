"""🤖 SI xizmatlari navbati: birining limiti tugasa yoki ishlamasa — keyingisi javob beradi.

Kalitlar .env da (bo'lmagani o'tkazib yuboriladi, hech biri bo'lmasa SI o'chiq turadi):
  ANTHROPIC_API_KEY · GROQ_API_KEY · CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID · OPENROUTER_API_KEY · ZAI_API_KEY · GEMINI_API_KEY
Ixtiyoriy: AI_ORDER=anthropic,groq,cloudflare,openrouter,zai,gemini  va  <NOM>_MODELS=model1,model2 (model eskirsa, shu yerda almashtiriladi).
Limit xizmat + model juftligi («slot») bo'yicha hisoblanadi; Cloudflare va OpenRouter'da kunlik limit butun hisobniki.
"""
import asyncio
import base64
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone

import aiohttp

log = logging.getLogger("ai")


class AIError(Exception):
    def __init__(self, msg, status=502):
        super().__init__(msg)
        self.status = status


KEYS: dict = {}          # 🔑 admin ilovadan kiritgan kalitlar (ai_keys.json) — .env dagidan ustun


def _env(k, d=""):
    return (KEYS.get(k) or os.getenv(k) or d).strip()


# 🔑 Ilovadan ulash: xizmat -> (nomi, kalit nomlari, kalit olinadigan sahifa, izoh)
CONNECT = {
    "groq": ("Groq", ["GROQ_API_KEY"], "https://console.groq.com/keys", "Tekin: GPT-OSS 120B, Qwen; ovozni ham tinglaydi"),
    "openrouter": ("OpenRouter", ["OPENROUTER_API_KEY"], "https://openrouter.ai/keys", "Tekin «:free» modellar: ERNIE, Particle, Nemotron, Gemma"),
    "zai": ("Z.ai", ["ZAI_API_KEY"], "https://z.ai/manage-apikey/apikey-list", "Tekin GLM-4.7-Flash"),
    "cloudflare": ("Cloudflare Workers AI", ["CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_API_TOKEN"], "https://dash.cloudflare.com/profile/api-tokens",
                   "Kuniga 10 000 neuron tekin. Token «Workers AI» ruxsati bilan; Account ID — bosh sahifada"),
    "gemini": ("Google Gemini", ["GEMINI_API_KEY"], "https://aistudio.google.com/app/apikey", "Ovoz va talaffuz bahosi; Yevropa serverida tekini ishlamasligi mumkin"),
    "anthropic": ("Claude", ["ANTHROPIC_API_KEY"], "https://console.anthropic.com/settings/keys", "Pullik, eng sifatli"),
}


def _mask(v):
    return "…" + v[-4:] if len(v) > 8 else "•••"


def keys_info() -> list:
    """Panel uchun: qaysi xizmat ulangan va kalit qayerda (ilova / server). Kalitning o'zi berilmaydi."""
    out = []
    for pid, (name, ks, url, note) in CONNECT.items():
        src = "app" if all(KEYS.get(k) for k in ks) else "server" if all((os.getenv(k) or "").strip() for k in ks) else None
        out.append({"id": pid, "name": name, "fields": ks, "url": url, "note": note, "src": src,
                    "mask": _mask(_env(ks[-1])) if src else "", "on": pid in P})
    return out


def _models(pid, default):
    return [x.strip() for x in _env(f"{pid.upper()}_MODELS", default).split(",") if x.strip()]


ORDER_DEFAULT = "anthropic,groq,cloudflare,openrouter,zai,gemini"
P: dict = {}            # id -> {name, base, key, models, free, shared}
_cool: dict = {}        # slot yoki xizmat -> (qachongacha epoch, sabab)
USE: dict = {}          # slot -> {"ok", "err", "tok"} — bugungi hisob (kurs_bot kv'da saqlaydi)
TOTAL_S = 100           # bitta so'rovga jami kutish (ilova 120 s kutadi)
DAY_RE = re.compile(r"per[\s_-]*day|perday|daily|\b[rt]pd\b", re.I)
GONE_RE = re.compile(r"decommission|model[_ ]not[_ ]found|does not exist|not a valid model|no such model|no longer available|no endpoints found|is not found", re.I)
GEO_RE = re.compile(r"location is not supported|unsupported[_ ]country|not available in your (?:country|region)", re.I)
REASON = {"limit": "qisqa limit", "kun": "kunlik limit tugagan", "kalit": "kalit noto‘g‘ri yoki ruxsat yo‘q", "model": "model topilmadi",
          "hudud": "bu hududda ishlamaydi", "pul": "hisobda mablag‘ yo‘q", "aloqa": "javob bermadi"}


def setup():
    """.env o'qilgandan keyin chaqiriladi."""
    P.clear()
    acc = _env("CLOUDFLARE_ACCOUNT_ID")
    allp = {
        "anthropic": dict(name="Claude", key=_env("ANTHROPIC_API_KEY"), base=_env("AI_BASE_ANTHROPIC", "https://api.anthropic.com/v1"),
                          models=[_env("KURS_MODEL") or _env("COACH_MODEL") or "claude-sonnet-5-5"], free=False, shared=False),
        "groq": dict(name="Groq", key=_env("GROQ_API_KEY"), base=_env("AI_BASE_GROQ", "https://api.groq.com/openai/v1"),
                     models=_models("groq", "openai/gpt-oss-120b,qwen/qwen3.8-27b"), free=True, shared=False),
        "cloudflare": dict(name="Cloudflare", key=_env("CLOUDFLARE_API_TOKEN") if acc else "",
                           base=_env("AI_BASE_CLOUDFLARE", f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/v1"),
                           models=_models("cloudflare", "@cf/openai/gpt-oss-120b,@cf/google/gemma-4-26b-a4b-it,@cf/zai-org/glm-4.7-flash,@cf/mistralai/mistral-small-3.1-24b-instruct"), free=True, shared=True),
        "openrouter": dict(name="OpenRouter", key=_env("OPENROUTER_API_KEY"), base=_env("AI_BASE_OPENROUTER", "https://openrouter.ai/api/v1"),
                           models=_models("openrouter", "baidu/ernie-5.5-flash-preview:free,particle-ai/particle-1:free,nvidia/nemotron-3-ultra-550b-a55b:free,google/gemma-4-31b-it:free,openrouter/free"), free=True, shared=True),
        "zai": dict(name="Z.ai", key=_env("ZAI_API_KEY"), base=_env("AI_BASE_ZAI", "https://api.z.ai/api/paas/v4"),
                    models=_models("zai", "glm-4.7-flash"), free=True, shared=False),
        "gemini": dict(name="Gemini", key=_env("GEMINI_API_KEY"), base=_env("AI_BASE_GEMINI", "https://generativelanguage.googleapis.com/v1beta"),
                       models=_models("gemini", _env("GEMINI_MODEL") or "gemini-3.8-flash,gemini-3.5-flash"), free=True, shared=False),
    }
    for pid in [x.strip().lower() for x in _env("AI_ORDER", ORDER_DEFAULT).split(",")]:
        if pid in allp and pid not in P and allp[pid]["key"]:
            P[pid] = allp[pid]


def on() -> bool:
    return bool(P)


def has_free() -> bool:
    return any(p["free"] for p in P.values())


def free_only() -> bool:
    return bool(P) and all(p["free"] for p in P.values())


def voice_on() -> bool:
    return any(x in P for x in ("gemini", "groq", "cloudflare"))


def _blocked(*keys):
    t = time.time()
    for k in keys:
        c = _cool.get(k)
        if c and c[0] > t:
            return c
    return None


def _set_cool(key, sec, why):
    _cool[key] = (time.time() + max(2, min(86400, sec)), why)


def _midnight():
    n = datetime.now(timezone.utc)
    return ((n + timedelta(days=1)).replace(hour=0, minute=2, second=0, microsecond=0) - n).total_seconds()


def _count(slot, ok, tok=0):
    u = USE.setdefault(slot, {"ok": 0, "err": 0, "tok": 0})
    u["ok" if ok else "err"] += 1
    u["tok"] += int(tok or 0)


def _fail(pid, model, status, headers, text):
    """Xato turiga qarab xizmatni yoki modelni vaqtincha chetga oladi."""
    slot, text = f"{pid}|{model}", str(text or "")[:3000]
    _count(slot, False)
    log.warning("SI %s: HTTP %s %s", slot, status, re.sub(r"\s+", " ", text)[:200])
    if GEO_RE.search(text):
        return _set_cool(pid, 86400, "hudud")
    if status == 429:
        day = bool(DAY_RE.search(text))
        try:
            ra = float(headers.get("retry-after") or 0)
        except (TypeError, ValueError):
            ra = 0
        if day:
            return _set_cool(pid if P[pid]["shared"] else slot, ra or _midnight(), "kun")
        return _set_cool(slot, ra or 60, "limit")
    if status in (401, 403):
        return _set_cool(pid, 3600, "kalit")
    if status == 402:
        return _set_cool(pid, 6 * 3600, "pul")
    if GONE_RE.search(text) or status == 404:
        return _set_cool(slot, 86400, "model")
    if status in (400, 413, 422):
        return None                                  # so'rovning o'zi bu modelga to'g'ri kelmadi (uzun) — keyingisi, chetga olinmaydi
    return _set_cool(slot, 60, "aloqa")


def _slots(prefer=None):
    """Hozir ishlatsa bo'ladiganlar — tartib bilan; tanlangan AI (prefer) birinchi, qolganlari zaxira."""
    s = [(pid, m) for pid, p in P.items() for m in p["models"] if not _blocked(pid, f"{pid}|{m}")]
    return sorted(s, key=lambda x: mkey(x[1]) != prefer) if prefer else s


# ---------------------------- 🤖 Ustozda AI tanlash: bitta model bir nechta xizmatda bo'lsa — bitta tanlov ----------------------------
KNOWN = {  # kalit -> (nomi, kimniki, belgi, izoh)
    "gpt-oss-120b": ("GPT-OSS 120B", "OpenAI", "🟢", "Tez, o‘zbekcha tushuntirishi yaxshi"),
    "ernie-5.5-flash-preview": ("ERNIE 5.5", "Baidu", "🔵", "Qisqa va aniq javob"),
    "particle-1": ("Particle 1", "Particle AI", "🟣", "Tez va qisqa"),
    "nemotron-3-ultra-550b-a55b": ("Nemotron 3 Ultra", "NVIDIA", "🟩", "Batafsil, lekin sekin — 30 soniyagacha"),
    "qwen3.8-27b": ("Qwen 3.8", "Alibaba", "🟠", "Juda tez, o‘zbekchasi o‘rtacha"),
    "gemma-4-31b-it": ("Gemma 4", "Google", "🔷", "Tez-tez band bo‘ladi"),
    "gemma-4-26b-a4b-it": ("Gemma 4 Mini", "Google", "🔹", "Yengil model"),
    "glm-4.7-flash": ("GLM 4.7 Flash", "Z.ai", "⚫", "Yengil model"),
    "mistral-small-3.1-24b-instruct": ("Mistral Small", "Mistral AI", "🟧", "Yengil model"),
}


def mkey(model) -> str:
    return re.sub(r":free$", "", model.split("/")[-1])


def label(model) -> str:
    k = mkey(model)
    if k in KNOWN:
        return KNOWN[k][0]
    return "Boshqa tekin AI" if k == "free" else re.sub(r"\b[a-z]", lambda m: m.group(0).upper(), k.replace("-", " "))


def choices() -> list:
    """Ustoz sahifasidagi AI ro'yxati: hozir tayyormi yoki necha daqiqadan keyin."""
    t, out, lefts = time.time(), {}, {}
    for pid, p in P.items():
        for m in p["models"]:
            k = mkey(m)
            if k == "free":                                  # openrouter/free — tasodifiy model, faqat zaxira
                continue
            nm, by, icon, note = KNOWN.get(k) or (label(m), p["name"], "🤖", "")
            out.setdefault(k, {"id": k, "name": nm, "by": by, "icon": icon, "note": note})
            lefts.setdefault(k, []).append(max((_cool[x][0] - t for x in (pid, f"{pid}|{m}") if x in _cool), default=0))
    for k, o in out.items():
        lf = min(lefts[k])
        o["ok"], o["min"] = lf <= 0, max(1, round(lf / 60)) if lf > 0 else 0
    return list(out.values())


def _none_error():
    if not P:
        return AIError("🧑‍🏫 SI ustoz tez orada ishga tushadi.", 503)
    cs = [c for c in (_blocked(pid, f"{pid}|{m}") for pid, p in P.items() for m in p["models"]) if c]
    if cs and len(cs) == sum(len(p["models"]) for p in P.values()):
        left = min(c[0] for c in cs) - time.time()
        if any(c[1] in ("kun", "limit") for c in cs):
            if left <= 900:
                return AIError(f"SI hozir band — taxminan {max(1, round(left / 60))} daqiqadan keyin qayta urinib ko‘ring.", 503)
            return AIError("Bugungi SI limiti tugadi — ertaga yana ishlaydi.", 503)
    return AIError("SI hozir javob bermadi — birozdan keyin qayta urinib ko‘ring.", 502)


def _request(pid, model, system, messages, max_tokens, stream):
    """(url, headers, json) — Claude o'z formatida, qolganlari OpenAI formatida."""
    p = P[pid]
    if pid == "anthropic":
        b = {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages}
        if stream:
            b["stream"] = True
        return p["base"] + "/messages", {"x-api-key": p["key"], "anthropic-version": "2023-06-01"}, b
    b = {"model": model, "max_tokens": max_tokens, "messages": [{"role": "system", "content": system}] + messages}
    if "gpt-oss" in model:
        b["max_tokens"] = max_tokens + 800           # fikrlash ham shu hisobdan ketadi
        if pid == "groq":
            b["reasoning_effort"] = "low"
    elif pid == "openrouter":
        b["max_tokens"] = max_tokens + 1200          # fikrlaydigan modellar javobni kesib qo'ymasin
        b["reasoning"] = {"effort": "low"}
    elif pid == "zai":
        b["thinking"] = {"type": "disabled"}
    if stream:
        b["stream"] = True
        if pid != "zai":
            b["stream_options"] = {"include_usage": True}
    return p["base"] + ("/openai" if pid == "gemini" else "") + "/chat/completions", {"Authorization": "Bearer " + p["key"]}, b


def _strip(t):
    return re.sub(r"^\s*<think>.*?(?:</think>|\Z)", "", t or "", flags=re.S).strip()


def _est(system, messages, out):
    return (len(system) + sum(len(str(m.get("content") or "")) for m in messages) + len(out)) // 3


async def complete(system, messages, max_tokens=1500, check=None, bepul=False):
    """bepul=True — pullik Claude chaqirilmaydi (yordamchi robot). (matn, token). check(matn) False bo'lsa (masalan, JSON buzuq) — keyingi xizmat; ko'pi bilan 3 ta yaroqsiz javob."""
    t0, bad, last = time.time(), 0, ""
    slots = [x for x in _slots() if not bepul or x[0] != "anthropic"]
    if not slots:
        raise _none_error()
    async with aiohttp.ClientSession(trust_env=True) as s:
        for pid, model in slots:
            left = TOTAL_S - (time.time() - t0)
            if left < 5 or bad >= 3:
                break
            if _blocked(pid, f"{pid}|{model}"):
                continue
            url, h, b = _request(pid, model, system, messages, max_tokens, False)
            try:
                async with s.post(url, headers=h, json=b, timeout=aiohttp.ClientTimeout(total=min(left, 90 if pid == "anthropic" else 60))) as r:
                    raw = await r.text()
                    if r.status != 200:
                        _fail(pid, model, r.status, r.headers, raw)
                        continue
                j = json.loads(raw)
                if pid == "anthropic":
                    txt = "".join(x.get("text", "") for x in j.get("content", []) if x.get("type") == "text")
                    u = j.get("usage") or {}
                    tok = int(u.get("input_tokens") or 0) + int(u.get("output_tokens") or 0)
                else:
                    if j.get("error"):                # OpenRouter ba'zan xatoni 200 ichida qaytaradi
                        e = j["error"] if isinstance(j["error"], dict) else {}
                        _fail(pid, model, int(e.get("code") or 502) if str(e.get("code") or "").isdigit() else 502, {}, raw)
                        continue
                    txt = (j["choices"][0].get("message") or {}).get("content") or ""
                    tok = int((j.get("usage") or {}).get("total_tokens") or 0)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
                _fail(pid, model, 0, {}, type(e).__name__)
                continue
            txt = _strip(txt)
            if not txt or (check and not check(txt)):
                bad += bool(txt)
                last = txt or last
                _count(f"{pid}|{model}", False, tok)
                log.warning("SI %s|%s: yaroqsiz javob (%s belgi)", pid, model, len(txt))
                continue
            _count(f"{pid}|{model}", True, tok or _est(system, messages, txt))
            return txt, tok or _est(system, messages, txt)
    if bad and last:
        raise AIError("SI javobini o‘qib bo‘lmadi — qayta urinib ko‘ring.", 502)
    raise _none_error()


async def stream(system, messages, max_tokens=1200, usage=None, prefer=None):
    """Javobni bo'lak-bo'lak beradi. Birinchi so'z chiqquncha xizmat almashadi; matn boshlangach — almashtirib bo'lmaydi."""
    slots, t0 = _slots(prefer), time.time()
    if not slots:
        raise _none_error()
    async with aiohttp.ClientSession(trust_env=True) as s:
        for pid, model in slots:
            left = TOTAL_S - (time.time() - t0)
            if left < 5:
                break
            if _blocked(pid, f"{pid}|{model}"):
                continue
            url, h, b = _request(pid, model, system, messages, max_tokens, True)
            started, out, hold, thinking, tok, fin = False, "", "", None, 0, False
            try:
                async with s.post(url, headers=h, json=b, timeout=aiohttp.ClientTimeout(total=120, sock_connect=15, sock_read=min(left, 45))) as r:
                    if r.status != 200:
                        _fail(pid, model, r.status, r.headers, await r.text())
                        continue
                    async for raw in r.content:
                        line = raw.decode("utf-8", "ignore").strip()
                        if not line.startswith("data:"):
                            continue
                        if line[5:].strip() == "[DONE]":
                            fin = True
                            break
                        try:
                            ev = json.loads(line[5:].strip())
                        except ValueError:
                            continue
                        d = ""
                        if pid == "anthropic":
                            t = ev.get("type")
                            if t == "content_block_delta" and (ev.get("delta") or {}).get("type") == "text_delta":
                                d = ev["delta"].get("text") or ""
                            elif t in ("message_start", "message_delta"):
                                u = (ev.get("message") or {}).get("usage") or ev.get("usage") or {}
                                tok += int(u.get("input_tokens") or 0) + int(u.get("output_tokens") or 0)
                            elif t == "message_stop":
                                fin = True
                            elif t == "error":
                                raise ValueError("stream error")
                        else:
                            if ev.get("error"):
                                raise ValueError("stream error")
                            if ev.get("usage"):
                                tok = int(ev["usage"].get("total_tokens") or tok)
                            ch = (ev.get("choices") or [{}])[0] or {}
                            d = (ch.get("delta") or {}).get("content") or ""
                            fin = fin or bool(ch.get("finish_reason"))
                        if not d:
                            continue
                        if thinking is not False:           # boshidagi <think>…</think> ko'rsatilmaydi
                            hold += d
                            hs = hold.lstrip()
                            if thinking is None and (not hs or "<think>".startswith(hs)):
                                continue
                            thinking = hs.startswith("<think>")
                            if thinking:
                                if "</think>" not in hs:
                                    continue
                                hs = hs.split("</think>", 1)[1].lstrip()
                            if not hs:
                                continue                     # </think> dan keyingi bo'sh joy ham tashlanadi
                            thinking, d = False, hs
                        started = True
                        out += d
                        yield d
                if thinking is None and hold.strip():       # «<» kabi juda qisqa javob
                    started, out = True, hold
                    yield hold
                if not started:
                    _fail(pid, model, 0, {}, "bo'sh oqim")
                    continue
                if not fin:
                    raise ValueError("oqim chala")
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
                _fail(pid, model, 0, {}, f"{type(e).__name__} {e if isinstance(e, ValueError) else ''}")
                if started:
                    raise AIError("SI javobi uzildi — qayta urinib ko‘ring.", 502)
                continue
            tok = tok or _est(system, messages, out)
            _count(f"{pid}|{model}", True, tok)
            if usage is not None:
                usage["who"], usage["key"] = label(model), mkey(model)
                usage["tok"] = usage.get("tok", 0) + tok
            return
    raise _none_error()


# ---------------------------- 🎙 Ovoz: Gemini (matn + talaffuz) → Groq Whisper → Cloudflare Whisper (faqat matn) ----------------------------
EXT = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "m4a", "audio/x-m4a": "m4a", "audio/aac": "m4a", "audio/mpeg": "mp3", "audio/wav": "wav"}


async def hear(mime, b64, prompt, jparse):
    """{"transcript", "pronunciation"} — talaffuz bahosi faqat Gemini'da bor (boshqalarida None)."""
    cand = [("gemini", m) for m in (P.get("gemini") or {}).get("models", [])]
    if "groq" in P:
        cand.append(("groq", _env("GROQ_VOICE_MODEL", "whisper-large-v3-turbo")))
    if "cloudflare" in P:
        cand.append(("cloudflare", _env("CLOUDFLARE_VOICE_MODEL", "@cf/openai/whisper-large-v3-turbo")))
    cand.sort(key=lambda x: {"gemini": 0, "groq": 1, "cloudflare": 2}[x[0]])
    t0 = time.time()
    async with aiohttp.ClientSession(trust_env=True) as s:
        for pid, model in cand:
            slot, left = f"{pid}|{model}", TOTAL_S - (time.time() - t0)
            if left < 5:
                break
            if _blocked(pid, slot):
                continue
            p, kw = P[pid], {}
            if pid == "gemini":
                url, h = f"{p['base']}/models/{model}:generateContent", {"x-goog-api-key": p["key"]}
                kw["json"] = {"contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": mime, "data": b64}}]}],
                              "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
            elif pid == "groq":
                url, h = p["base"] + "/audio/transcriptions", {"Authorization": "Bearer " + p["key"]}
                try:
                    data = base64.b64decode(b64)
                except ValueError:
                    raise AIError("Ovoz fayli buzilgan — qayta yozib ko‘ring.", 400)
                f = aiohttp.FormData()
                f.add_field("file", data, filename="javob." + EXT.get(mime, "webm"), content_type=mime)
                for k, v in (("model", model), ("language", "en"), ("response_format", "verbose_json"), ("temperature", "0")):
                    f.add_field(k, v)
                kw["data"] = f
            else:
                url, h = re.sub(r"/v1$", "", p["base"]) + "/run/" + model, {"Authorization": "Bearer " + p["key"]}
                kw["json"] = {"audio": b64, "language": "en"}
            try:
                async with s.post(url, headers=h, timeout=aiohttp.ClientTimeout(total=min(left, 60)), **kw) as r:
                    raw = await r.text()
                    if r.status != 200:
                        _fail(pid, model, r.status, r.headers, raw)
                        continue
                j = json.loads(raw)
                if pid == "gemini":
                    out = jparse("".join(x.get("text", "") for x in j["candidates"][0]["content"]["parts"]))
                    if not isinstance(out, dict):
                        _count(slot, False)
                        continue
                elif pid == "groq":
                    sg = j.get("segments") or []             # Whisper jimlikda ham gap «eshitadi» — shunday bo'laklar tashlanadi
                    txt = " ".join(str(x.get("text") or "").strip() for x in sg if float(x.get("no_speech_prob") or 0) < 0.6) if sg else str(j.get("text") or "")
                    out = {"transcript": txt.strip(), "pronunciation": None}
                else:
                    out = {"transcript": str((j.get("result") or {}).get("text") or "").strip(), "pronunciation": None}
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
                _fail(pid, model, 0, {}, type(e).__name__)
                continue
            _count(slot, True)
            return out
    raise AIError("Ovozni tinglash xizmati hozir javob bermadi — birozdan keyin qayta urinib ko‘ring yoki klaviatura mikrofonidan foydalaning.", 502)


# ---------------------------- 📊 Admin paneli ----------------------------
def status() -> list:
    t, out = time.time(), []
    for pid, p in P.items():
        ms = []
        seen = list(p["models"]) + [k.split("|", 1)[1] for k in USE if k.startswith(pid + "|") and k.split("|", 1)[1] not in p["models"]]
        for m in seen:
            c, u = _blocked(pid, f"{pid}|{m}"), USE.get(f"{pid}|{m}") or {}
            ms.append({"m": m, "ok": u.get("ok", 0), "err": u.get("err", 0), "tok": u.get("tok", 0),
                       "why": REASON.get(c[1], c[1]) if c else None, "min": max(1, round((c[0] - t) / 60)) if c else 0})
        out.append({"id": pid, "name": p["name"], "free": p["free"], "models": ms})
    return out


_KLOCK = asyncio.Lock()     # kalit sinovlari navbat bilan (ikki marta bosilsa bir-birini buzmasin)


async def try_keys(pid, vals: dict, save) -> dict:
    """Yangi kalitni sinab ko'radi: ishlasa — save(KEYS) bilan saqlanadi, ishlamasa — eskisi qoladi. vals da bo'sh qiymat — o'chirish.
    Xizmat kalitni qabul qilib, faqat «band» desa (429, 5xx, model yo'q) — kalit to'g'ri, saqlanadi (busy=True)."""
    async with _KLOCK:
        return await _try_keys(pid, vals, save)


async def _try_keys(pid, vals, save):
    old = dict(KEYS)
    for k, v in vals.items():
        if v:
            KEYS[k] = v
        else:
            KEYS.pop(k, None)
    setup()
    if not any(vals.values()):
        save(dict(KEYS))
        return {"ok": True}
    if pid not in P:
        KEYS.clear(); KEYS.update(old); setup()
        return {"ok": False, "err": "kalit to‘liq emas"}
    _cool.pop(pid, None)
    for m in P[pid]["models"]:
        _cool.pop(f"{pid}|{m}", None)
    r = await _one(pid, 20)
    if not r["ok"] and r.get("auth"):
        r = {**r, "ok": True, "busy": True}
    if r["ok"]:
        save(dict(KEYS))
    else:
        KEYS.clear(); KEYS.update(old); setup()
    return r


async def _one(pid, tmo=25):
    if pid not in P:
        return {"id": pid, "name": pid, "ok": False, "err": "ulanmagan"}
    p, err, auth = P[pid], "", False
    async with aiohttp.ClientSession(trust_env=True) as s:
        for m in p["models"]:
            url, h, b = _request(pid, m, "Reply with one word.", [{"role": "user", "content": "Say OK"}], 200, False)
            t0 = time.time()
            try:
                async with s.post(url, headers=h, json=b, timeout=aiohttp.ClientTimeout(total=tmo)) as r:
                    raw = await r.text()
                    auth = auth or ((r.status in (404, 408, 409, 429) or r.status >= 500) and not GEO_RE.search(raw))   # kalit qabul qilindi, faqat band
                    if r.status == 200 and '"error":{' not in raw.replace(" ", "")[:200]:
                        _cool.pop(pid, None)
                        _cool.pop(f"{pid}|{m}", None)
                        _count(f"{pid}|{m}", True, 30)
                        return {"id": pid, "name": p["name"], "ok": True, "m": m, "ms": round((time.time() - t0) * 1000)}
                    _fail(pid, m, r.status if r.status != 200 else 502, r.headers, raw)
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                _fail(pid, m, 0, {}, type(e).__name__)
            c = _blocked(pid, f"{pid}|{m}")
            err = REASON.get(c[1], c[1]) if c else "so‘rov qabul qilinmadi"
            if c and c[1] in ("kalit", "pul", "hudud"):
                break                                    # kalit butun xizmatga yaramaydi — boshqa modelni sinash shart emas
    return {"id": pid, "name": p["name"], "ok": False, "err": err, "auth": auth}


async def test() -> list:
    """Har xizmatga bittadan qisqa so'rov (chetga olingan bo'lsa ham) — kalit ishlayaptimi."""
    async def one(pid):                 # ilova 2 daqiqa kutadi — har xizmatga ko'pi bilan 90 s
        try:
            return await asyncio.wait_for(_one(pid, 15), 90)
        except asyncio.TimeoutError:
            return {"id": pid, "name": P[pid]["name"] if pid in P else pid, "ok": False, "err": "javob bermadi"}
    return list(await asyncio.gather(*(one(x) for x in list(P))))
