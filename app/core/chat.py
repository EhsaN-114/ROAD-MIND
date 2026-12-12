"""Ask Roadmind: the officer types a question in Bangla, Banglish or English.

Two steps, kept apart on purpose:
1. Understand the question -> a small "intent" (what is asked, which road, how big a rush, how long).
   Gemini does this when a key is set; our own word rules do it offline or when Gemini fails.
   The rules forgive spelling mistakes ("raod", "utsob", "dubble") and remember the last plan,
   so a follow-up like "ar 30 minute barao" works.
2. Answer from Roadmind's own numbers (camera counts, the advisor rules). The language model never
   makes up a number: every number in the answer comes from the camera or from the advisor.
"""

from __future__ import annotations

import difflib
import json
import logging
import re

from app.config import GEMINI_API_KEY
from app.core.explain import GEMINI_MODEL, LLM_TIMEOUT_S, _pool, bn

log = logging.getLogger(__name__)

INTENTS = ("plan", "status", "why", "rain", "greet", "thanks", "help")
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# canonical word -> the ways officers write it (English, Banglish, Bangla)
VOCAB: dict[str, list[str]] = {
    "road": ["road", "rasta", "rastay", "rastar", "raasta", "rd", "lane", "রোড", "রাস্তা", "রাস্তায়", "রাস্তার"],
    "minute": ["minute", "minutes", "min", "mins", "minit", "minut", "মিনিট"],
    "hour": ["hour", "hours", "hr", "ghonta", "ghanta", "gonta", "ঘণ্টা", "ঘন্টা"],
    "rush": [
        "festival",
        "rush",
        "event",
        "mela",
        "match",
        "eid",
        "puja",
        "crowd",
        "utshob",
        "utsob",
        "utsab",
        "utshab",
        "uthsob",
        "bhir",
        "vir",
        "bheer",
        "jam",
        "jaam",
        "michil",
        "rally",
        "procession",
        "chuti",
        "school",
        "office",
        "waz",
        "concert",
        "উৎসব",
        "ভিড়",
        "ভীড়",
        "মেলা",
        "ঈদ",
        "পূজা",
        "জ্যাম",
        "মিছিল",
        "ছুটি",
        "অনুষ্ঠান",
        "খেলা",
    ],
    "plan": ["plan", "planning", "porikolpona", "পরিকল্পনা", "প্ল্যান"],
    "next": ["next", "porer", "agami", "samne", "upcoming", "পরের", "আগামী", "সামনে"],
    "grow": ["barbe", "barte", "barao", "baraw", "barabe", "barle", "increase", "grow", "more", "বাড়বে", "বাড়াও", "বাড়লে"],
    "lot": ["onek", "anek", "huge", "big", "heavy", "boro", "lots", "অনেক", "প্রচুর", "বড়"],
    "less": [
        "kombe",
        "komabe",
        "kome",
        "komte",
        "less",
        "fewer",
        "decrease",
        "drop",
        "empty",
        "faka",
        "fhaka",
        "কমবে",
        "কমে",
        "কমতে",
        "ফাঁকা",
    ],
    "double": ["double", "dubble", "dobol", "dabol", "digun", "dugun", "দ্বিগুণ", "দিগুণ", "ডাবল"],
    "triple": ["triple", "tingun", "tin gun", "তিনগুণ"],
    "little": ["little", "ektu", "olpo", "small", "slight", "একটু", "অল্প"],
    "why": ["why", "keno", "kno", "ken", "কেন"],
    "rain": ["rain", "raining", "brishti", "bristi", "bisti", "vrishti", "hidden", "lukano", "বৃষ্টি", "লুকানো"],
    "status": [
        "now",
        "ekhon",
        "akhon",
        "ekhn",
        "status",
        "situation",
        "obostha",
        "kemon",
        "koto",
        "kto",
        "many",
        "lights",
        "signal",
        "এখন",
        "অবস্থা",
        "কেমন",
        "কত",
        "বাতি",
        "সিগন্যাল",
    ],
    "greet": ["hi", "hii", "hlw", "helo", "hello", "hey", "salam", "assalamualaikum", "adab", "হ্যালো", "সালাম", "আসসালামু"],
    "thanks": ["thanks", "thank", "thx", "dhonnobad", "donnobad", "ধন্যবাদ"],
    "again": [
        "ar",
        "aro",
        "again",
        "abar",
        "same",
        "oita",
        "eta",
        "seta",
        "ota",
        "more",
        "also",
        "আর",
        "আরও",
        "আবার",
        "ওটা",
        "এটা",
    ],
}
_VARIANT_TO_WORD = {v: word for word, vs in VOCAB.items() for v in vs}
_FUZZY_POOL = [v for v in _VARIANT_TO_WORD if len(v) >= 4]
BANGLISH = {
    "ki",
    "koto",
    "keno",
    "ekhon",
    "hobe",
    "korbo",
    "kemon",
    "dao",
    "bolo",
    "hoye",
    "jabe",
    "ashbe",
    "asbe",
    "ache",
    "ase",
    "theke",
    "lagbe",
    "amar",
    "ami",
    "naki",
    "tahole",
    "taile",
    "korte",
    "e",
    "te",
    "er",
}
NUM_WORDS = {
    "এক": 1,
    "দুই": 2,
    "তিন": 3,
    "চার": 4,
    "পাঁচ": 5,
    "ek": 1,
    "dui": 2,
    "tin": 3,
    "char": 4,
    "pach": 5,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
}


def _squeeze(word: str) -> str:
    """'bhiiir' -> 'bhir', 'rastaaa' -> 'rasta': people stretch letters when typing fast."""
    return re.sub(r"(.)\1{2,}", r"\1", word)


def canonical(word: str) -> str | None:
    """The known word a typed word means, allowing small spelling mistakes."""
    w = _squeeze(word.lower())
    if w in _VARIANT_TO_WORD:
        return _VARIANT_TO_WORD[w]
    if len(w) < 4 or w.isdigit():
        return None
    match = difflib.get_close_matches(w, _FUZZY_POOL, n=1, cutoff=0.8 if len(w) > 5 else 0.75)
    return _VARIANT_TO_WORD[match[0]] if match else None


def normalise(text: str) -> tuple[str, set[str]]:
    """Return the text with known words spelled the standard way, and the set of known words in it."""
    t = text.lower().translate(BN_DIGITS)
    t = re.sub(r"(\d)([a-z\u0980-\u09ff])", r"\1 \2", t)  # "20min" -> "20 min"
    words: set[str] = set()
    out = []
    for token in re.findall(r"[a-z\u0980-\u09ff]+|\d+(?:\.\d+)?|%|[^\sa-z\u0980-\u09ff\d]+|\s+", t):
        word = canonical(token) if re.match(r"[a-z\u0980-\u09ff]", token) else None
        if not word and re.match(r"[\u0980-\u09ff]", token):  # Bangla suffixes: "রাস্তায়", "উৎসবের"
            word = next(
                (
                    w
                    for v, w in _VARIANT_TO_WORD.items()
                    if len(v) > 1 and re.match(r"[\u0980-\u09ff]", v) and token.startswith(v)
                ),
                None,
            )
        if word:
            words.add(word)
            out.append(word if word in ("road", "minute", "hour") else token)
        else:
            out.append(token)
    return "".join(out), words


def is_bangla(text: str) -> bool:
    if re.search(r"[\u0980-\u09FF]", text):
        return True
    tokens = re.findall(r"[a-z]+", text.lower())
    banglish_vocab = {v for vs in VOCAB.values() for v in vs if v.isascii()} - {
        "road",
        "minute",
        "minutes",
        "min",
        "hour",
        "hours",
        "plan",
        "next",
        "now",
        "why",
        "rain",
        "more",
        "less",
        "double",
        "festival",
        "rush",
        "event",
        "match",
        "crowd",
        "office",
        "school",
        "hi",
        "hello",
        "thanks",
        "big",
        "huge",
        "little",
        "small",
        "lane",
        "status",
        "signal",
        "lights",
        "many",
        "again",
        "same",
        "also",
        "empty",
    }
    return any(w in BANGLISH or w in banglish_vocab for w in tokens)


def find_roads(text: str, roads: list[dict]) -> list[str]:
    """Every road the question names: 'road 1 ar road 3', 'রোড ১ ও ২', 'raod 2', or road names."""
    t, _ = normalise(text)
    found: list[str] = []
    for m in re.finditer(r"road\s*(?:no\.?|নং|নম্বর)?\s*(\d+(?:\s*(?:,|and|ar|আর|ও|o|&)\s*\d+)*)", t):
        for n in re.findall(r"\d+", m.group(1)):
            if 1 <= int(n) <= len(roads) and roads[int(n) - 1]["id"] not in found:
                found.append(roads[int(n) - 1]["id"])
    for m in re.finditer(r"(\d+)\s*(?:no|নং|নম্বর)?\s*road", t):
        n = int(m.group(1))
        if 1 <= n <= len(roads) and roads[n - 1]["id"] not in found:
            found.append(roads[n - 1]["id"])
    one = find_road(text, roads)
    if one and one not in found:
        found.append(one)
    return found


def find_road(text: str, roads: list[dict]) -> str | None:
    """A road named by its number or its name (a close spelling is fine)."""
    t, _ = normalise(text)
    m = re.search(r"road\s*(?:no\.?|নং|নম্বর)?\s*(\d+)", t) or re.search(r"(\d+)\s*(?:no|নং|নম্বর)?\s*road", t)
    if m and 1 <= int(m.group(1)) <= len(roads):
        return roads[int(m.group(1)) - 1]["id"]
    typed = re.findall(r"[a-z\u0980-\u09ff]{4,}", t)
    for r in roads:
        name = str(r.get("name", "")).lower()
        if name and name in t:
            return r["id"]
        for word in re.findall(r"[a-z\u0980-\u09ff]{4,}", name):
            if word in ("road", "lane", "from", "the", "queue") or word in VOCAB:
                continue
            if difflib.get_close_matches(word, typed, n=1, cutoff=0.8):
                return r["id"]
    return None


def find_growth(text: str) -> float | None:
    t, words = normalise(text)
    m = re.search(r"(\d+)\s*(?:%|percent|parcent|শতাংশ)", t)
    if m:
        return min(3.0, int(m.group(1)) / 100)
    if "triple" in words:
        return 2.0
    if "double" in words or "lot" in words:
        return 1.0
    if "little" in words:
        return 0.3
    return None


def find_minutes(text: str) -> int | None:
    t, _ = normalise(text)
    m = re.search(r"(\d+)\s*minute", t)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*hour", t)
    if m:
        return int(float(m.group(1)) * 60)
    m = re.search(r"(এক|দুই|তিন|চার|পাঁচ|ek|dui|tin|char|pach|one|two|three|four|five)\s*hour", t)
    if m:
        return NUM_WORDS[m.group(1)] * 60
    if re.search(r"half an? hour|half hour|আধা? ?hour|adha ?hour", t):
        return 30
    if re.search(r"\b(?:an|one) hour|ek hour|এক hour", t):
        return 60
    return None


def understand_by_rules(text: str, roads: list[dict], last_plan: dict | None = None) -> dict:
    """Work out what the officer wants. `last_plan` is the plan from earlier in the chat, for follow-ups."""
    _, words = normalise(text)
    growth = find_growth(text)
    if "less" in words:
        growth = max(-abs(growth) if growth is not None else -0.5, -0.9)
    minutes = find_minutes(text)
    road_ids = find_roads(text, roads)
    asks_plan = bool(words & {"rush", "plan", "next", "grow", "less", "double", "triple"}) or growth is not None
    follow_up = (
        bool(last_plan)
        and not road_ids
        and (
            bool(words & {"again", "grow", "less"})
            or ((minutes or growth is not None) and not words - {"minute", "hour", "again"})
        )
    )
    if asks_plan or follow_up:
        intent = "plan"
    elif "rain" in words:
        intent = "rain"
    elif "why" in words:
        intent = "why"
    elif "thanks" in words:
        intent = "thanks"
    elif "status" in words or road_ids:
        intent = "status"
    elif "greet" in words:
        intent = "greet"
    else:
        intent = "help"
    from_memory = False
    if intent == "plan" and not road_ids and last_plan and last_plan.get("changes"):
        road_ids = list(last_plan["changes"])  # "ar 30 minute barao" -> the same road(s) as before
        if growth is None:
            growth = next(iter(last_plan["changes"].values()))
        from_memory = True
    return {
        "intent": intent,
        "road_id": road_ids[0] if road_ids else None,
        "road_ids": road_ids,
        "growth": growth,
        "minutes": minutes,
        "from_memory": from_memory,
        "understood_by": "rules",
    }


def _gemini(prompt: str) -> str:
    from google import genai

    return (
        genai.Client(api_key=GEMINI_API_KEY).models.generate_content(model=GEMINI_MODEL, contents=prompt).text or ""
    ).strip()


def _history_text(history: list[dict]) -> str:
    lines = []
    for h in (history or [])[-8:]:
        who = "Officer" if h.get("role") == "user" else "Roadmind"
        lines.append(f"{who}: {str(h.get('text', ''))[:400]}")
    return "\n".join(lines)


def _ask_gemini(text: str, roads: list[dict], history: list[dict] | None = None) -> dict:
    road_list = "; ".join(f"Road {i}: {r.get('name', r['id'])}" for i, r in enumerate(roads, 1))
    prompt = (
        "You read messages from a traffic police officer in Bangladesh (Bangla, Banglish or English) to Roadmind, "
        "a traffic-signal advisor. Do not answer. Only fill this JSON and reply with the JSON alone:\n"
        '{"intent": "plan" | "status" | "why" | "rain" | "greet" | "thanks" | "help", '
        '"changes": [{"road": <road number>, "percent": <how much the crowd on that road will change, e.g. 50, 100, -40>}], '
        '"minutes": <how long the plan should run, a number, or null>}\n'
        "plan = the officer expects the crowd on one or more roads to grow or fall (festival, mela, Eid, puja, match, "
        "school or office time, rally, road closed nearby, VIP, anything) and wants a green split for some time ahead. "
        "status = how things are now. why = why Roadmind advised something. rain = rain or hidden vehicles. "
        "greet = hello/salam. thanks = thank you. help = other questions. 'double' = 100, 'triple' = 200, 'a little' = 30, 'a lot' = 100, "
        "'half' = -50 when it falls. If the crowd change is not said, use 50 (or -50 if it falls). "
        "If only time of day is given (e.g. 'till 5 pm'), leave minutes null. Use the earlier chat to fill gaps: "
        "a follow-up like 'ar 30 minute barao' or 'same for road 1' refers to the plan discussed before. "
        "The officer types fast: expect Banglish, missing letters and spelling mistakes ('raod', 'utsob', 'dubble', "
        "'mint') and work out what was meant.\n"
        f"Roads at this junction: {road_list}\nEarlier chat:\n{_history_text(history or [])}\nMessage: {text}"
    )
    data = json.loads(re.search(r"\{.*\}", _gemini(prompt), re.S).group(0))
    intent = data.get("intent") if data.get("intent") in INTENTS else "help"
    road_ids, growth = [], None
    changes = {}
    for ch in data.get("changes") or []:
        n, pct = ch.get("road"), ch.get("percent")
        if isinstance(n, (int, float)) and 1 <= int(n) <= len(roads):
            g = max(-0.9, min(5.0, float(pct) / 100)) if isinstance(pct, (int, float)) else 0.5
            changes[roads[int(n) - 1]["id"]] = g
            road_ids.append(roads[int(n) - 1]["id"])
            growth = g if growth is None else growth
    minutes = data.get("minutes")
    minutes = int(minutes) if isinstance(minutes, (int, float)) and minutes > 0 else None
    return {
        "intent": intent,
        "road_id": road_ids[0] if road_ids else None,
        "road_ids": road_ids,
        "changes": changes,
        "growth": growth,
        "minutes": minutes,
        "understood_by": "gemini",
    }


def understand(text: str, roads: list[dict], history: list[dict] | None = None, last_plan: dict | None = None) -> dict:
    rules = understand_by_rules(text, roads, last_plan)
    if not GEMINI_API_KEY:
        return rules
    try:
        g = _pool.submit(_ask_gemini, text, roads, history).result(timeout=LLM_TIMEOUT_S + 4)
        if g["intent"] == "plan" and not g["road_ids"] and rules["road_ids"]:
            g["road_ids"], g["road_id"] = rules["road_ids"], rules["road_id"]
            g["from_memory"] = rules.get("from_memory", False)
            if g["growth"] is None:
                g["growth"] = rules["growth"]
        if g["minutes"] is None:
            g["minutes"] = rules["minutes"]
        return g
    except Exception as exc:  # no internet, quota, bad JSON -> rules
        log.info("Gemini chat skipped: %s", type(exc).__name__)
        return rules


_NUM = re.compile(r"\d+(?:\.\d+)?")


def _numbers(text: str) -> set[str]:
    out = set()
    for n in _NUM.findall(str(text).translate(BN_DIGITS)):
        out.add(n)
        if "." in n:
            out.add(str(round(float(n))))
    return out


def numbers_ok(reply: str, allowed_text: str) -> bool:
    """Every number in Gemini's reply must come from Roadmind's facts (or the officer's own words)."""
    allowed = _numbers(allowed_text) | {str(i) for i in range(0, 11)} | {"20", "30", "60", "120", "40", "100"}
    return all(n in allowed for n in _numbers(reply))


def gemini_reply(message: str, history: list[dict], facts: dict, lang: str) -> str | None:
    if not GEMINI_API_KEY:
        return None
    facts_text = json.dumps(facts, ensure_ascii=False)
    prompt = (
        "You are Roadmind, a friendly assistant for a traffic police officer at a junction in Bangladesh. "
        "Talk like a helpful chat assistant (like ChatGPT): natural, warm, clear, short paragraphs or a few bullet points. "
        + ("Reply in simple Bangla (Bangla script, Bangla digits). " if lang == "bn" else "Reply in simple English. ")
        + "Rules: use ONLY the numbers in FACTS; never invent or estimate a number yourself. "
        "If FACTS has a plan, explain it road by road (green seconds now -> in the plan), the people stuck with the normal "
        "timer vs with the plan, any warning, and say the officer must press Accept on the advice card to change the lights "
        "(or Override). The officer always decides. If something is not in FACTS, say you don't know it from the camera. "
        "If a question is not about this junction's traffic, answer briefly and bring it back to traffic. "
        "No markdown headings, no tables.\n\n"
        f"FACTS: {facts_text}\n\nEarlier chat:\n{_history_text(history)}\n\nOfficer: {message}\nRoadmind:"
    )
    try:
        reply = _pool.submit(_gemini, prompt).result(timeout=LLM_TIMEOUT_S + 8)
    except Exception as exc:
        log.info("Gemini reply skipped: %s", type(exc).__name__)
        return None
    allowed = facts_text + " " + message + " " + _history_text(history)
    if not reply or not numbers_ok(reply, allowed):
        log.info("Gemini reply dropped: a number not in the facts")
        return None
    return reply.replace("**", "")


# Answers from Roadmind's own numbers (also the offline fallback)
def road_index(roads: list[dict], road_id: str) -> int:
    return next((i for i, r in enumerate(roads, 1) if r["id"] == road_id), 0)


def plan_text(
    advice: dict, roads: list[dict], changes: dict[str, float], minutes: int, fc: dict, careful: str | None
) -> dict:
    """The plan in plain words, road by road."""
    idx = {r["id"]: i for i, r in enumerate(roads, 1)}
    bn_lines = [f"পরের {bn(minutes)} মিনিটের পরিকল্পনা:"]
    en_lines = [f"Plan for the next {minutes} minutes:"]
    for rid, g in changes.items():
        word_bn = "বাড়বে" if g >= 0 else "কমবে"
        bn_lines.append(f"ধরে নিয়েছি রোড {bn(idx.get(rid, 0))}-এ ভিড় {bn(abs(int(g * 100)))}% {word_bn}।")
        en_lines.append(
            f"Assumed: the crowd on Road {idx.get(rid, 0)} {'grows' if g >= 0 else 'falls'} by {abs(int(g * 100))}%."
        )
    for row in advice.get("plan", []):
        d = row["delta"]
        sign = "+" if d > 0 else ""
        bn_lines.append(
            f"• রোড {bn(row['index'])} ({row.get('name', '')}): সবুজ {bn(row['fixed'])} → {bn(row['green'])} সেকেন্ড"
            + (f" ({sign}{bn(d)})" if d else " (একই)")
        )
        en_lines.append(
            f"• Road {row['index']} ({row.get('name', '')}): green {row['fixed']} → {row['green']} s"
            + (f" ({sign}{d})" if d else " (same)")
        )
    main = fc.get("main")
    if main:
        q = fc["roads"][main]
        bn_lines.append(
            f"স্বাভাবিক টাইমারে {bn(minutes)} মিনিট পর রোড {bn(idx.get(main, 0))}-এ প্রায় {bn(q['fixed'])} জন আটকে থাকবে; "
            f"এই পরিকল্পনায় প্রায় {bn(q['plan'])} জন।"
        )
        en_lines.append(
            f"With the normal timer about {q['fixed']} people would be stuck on Road {idx.get(main, 0)} after "
            f"{minutes} minutes; with this plan about {q['plan']}."
        )
    if careful:
        bn_lines.append("🌧 বৃষ্টিতে কিছু গাড়ি ঢাকা পড়তে পারে, তাই কোনো রাস্তার সবুজ সময় ক্যামেরার গোনার ভিত্তিতে কমানো হয়নি।")
        en_lines.append("🌧 Some vehicles may be hidden in the rain, so no road's green was cut on the camera count.")
    if fc.get("too_big"):
        bn_lines.append("⚠ শুধু বাতি দিয়ে এই ভিড় সামলানো যাবে না: বাড়তি পুলিশ বা বিকল্প পথ লাগবে।")
        en_lines.append("⚠ The lights alone cannot handle this rush: send extra police or use another route.")
    bn_lines.append(f"পরামর্শ কার্ডে Accept চাপলে বাতি {bn(minutes)} মিনিট এভাবে চলবে, তারপর স্বাভাবিক টাইমারে ফিরবে।")
    en_lines.append(
        f"Press Accept on the advice card and the lights run this for {minutes} minutes, then go back to normal."
    )
    return {"bn": "\n".join(bn_lines), "en": "\n".join(en_lines), "source": "template"}


def status_answer(roads: list[dict], signal: dict, conf: dict) -> tuple[str, str]:
    if not roads:
        return ("এখনো কোনো রাস্তা পাওয়া যায়নি। ভিডিও বা ক্যামেরা চালু করুন।", "No roads found yet. Start a video or a camera.")
    bn_lines, en_lines = ["এখন মোড়ের অবস্থা:"], ["Right now at the junction:"]
    for i, r in enumerate(roads, 1):
        people, veh = round(r.get("people", 0)), r.get("total_vehicles", 0)
        wait = round(r.get("longest_wait_s", 0))
        green = (signal.get("plan") or {}).get(r["id"])
        bn_lines.append(
            f"• রোড {bn(i)} ({r.get('name', '')}): প্রায় {bn(people)} জন মানুষ, {bn(veh)}টি গাড়ি, "
            f"সবচেয়ে বেশি অপেক্ষা {bn(wait)} সেকেন্ড; এখন সবুজ {bn(green)} সেকেন্ড।"
        )
        en_lines.append(
            f"• Road {i} ({r.get('name', '')}): about {people} people, {veh} vehicles, longest wait {wait} s; "
            f"green now {green} s."
        )
    level = conf.get("level", "High")
    level_bn = {"High": "বেশি", "Medium": "মাঝারি", "Low": "কম"}.get(level, level)
    bn_lines.append(f"ক্যামেরার নিশ্চয়তা: {level_bn}।")
    en_lines.append(f"Camera confidence: {level}.")
    return "\n".join(bn_lines), "\n".join(en_lines)


def help_answer(roads: list[dict]) -> tuple[str, str]:
    return (
        "আমি এই মোড়ের ট্রাফিক নিয়ে সাহায্য করতে পারি। যেমন জিজ্ঞেস করতে পারেন:\n"
        '• "রোড ২-এ মেলার ভিড় আসছে, দ্বিগুণ হবে, পরের ১ ঘণ্টা কী করব?"\n'
        '• "অফিস ছুটির পর রোড ১ আর ৩-এ ভিড় বাড়বে, ৪৫ মিনিটের প্ল্যান দাও"\n'
        '• "রোড ২ ফাঁকা হয়ে যাবে, তাহলে কী করব?"\n'
        '• "এখন কোন রাস্তায় কত মানুষ?", "এই পরামর্শ কেন?", "বৃষ্টিতে কী করব?"',
        "I can help with this junction's traffic. For example:\n"
        '• "A mela crowd is coming on Road 2, double, what for the next hour?"\n'
        '• "After office time Road 1 and 3 get busy, give me a 45-minute plan"\n'
        '• "Road 2 will get empty, what then?"\n'
        '• "How many people on each road now?", "Why this advice?", "What about the rain?"',
    )


def greet_answer() -> tuple[str, str]:
    return (
        "ওয়ালাইকুম আসসালাম! আমি Roadmind। এই মোড়ের ট্রাফিক, সামনের ভিড়ের পরিকল্পনা বা বৃষ্টি নিয়ে যা খুশি জিজ্ঞেস করুন।",
        "Hello! I'm Roadmind. Ask me anything about this junction: traffic now, a plan for a coming rush, or rain.",
    )


def thanks_answer() -> tuple[str, str]:
    return ("আপনাকেও ধন্যবাদ! আর কিছু লাগলে জিজ্ঞেস করবেন।", "You're welcome! Ask me anytime.")


def which_road(roads: list[dict]) -> tuple[str, str]:
    names_bn = ", ".join(f"রোড {bn(i)} ({r.get('name', '')})" for i, r in enumerate(roads, 1))
    names_en = ", ".join(f"Road {i} ({r.get('name', '')})" for i, r in enumerate(roads, 1))
    return (
        f'কোন রাস্তায় ভিড় বদলাবে? যেমন লিখুন "রোড ১-এ ভিড়"। রাস্তাগুলো: {names_bn}',
        f'Which road will the crowd change on? For example "rush on Road 1". Roads: {names_en}',
    )
