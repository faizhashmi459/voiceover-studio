"""
USA Voiceover Studio — free, unlimited AI voiceovers for YouTube
----------------------------------------------------------------
Run:   python voiceover.py   (or double-click start.command / the Dock app)
Opens: http://localhost:7860

No length limit: long scripts are split into sentences, generated 4 at a time,
retried automatically if a piece fails, and stitched into one MP3 + SRT captions.
Files are saved in the "output" folder next to this file.

Needs: Python 3.9+, internet, and:  pip install edge-tts
"""

import asyncio
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

try:
    import edge_tts
except ImportError:
    print("edge-tts is not installed. Run:  pip install edge-tts")
    sys.exit(1)

PORT = 7860
HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "output")
try:
    os.makedirs(OUT_DIR, exist_ok=True)
except Exception:
    OUT_DIR = os.path.join(HERE, "output")  # fallback: old location
    os.makedirs(OUT_DIR, exist_ok=True)

PARALLEL = 4          # sentences generated at the same time
RETRIES = 4           # attempts per sentence before giving up
MAX_PIECE = 700       # characters per request (long sentences are split further)
WORDS_PER_CAPTION = 3 # Shorts-style captions

VOICES = [
    ("en-US-AndrewMultilingualNeural", "Andrew HD", "Male · warm storyteller", True),
    ("en-US-BrianMultilingualNeural", "Brian HD", "Male · natural, conversational", True),
    ("en-US-AvaMultilingualNeural", "Ava HD", "Female · expressive, human-like", True),
    ("en-US-EmmaMultilingualNeural", "Emma HD", "Female · clear, natural", True),
    ("en-US-AndrewNeural", "Andrew", "Male · warm, confident", False),
    ("en-US-BrianNeural", "Brian", "Male · casual, friendly", False),
    ("en-US-ChristopherNeural", "Christopher", "Male · deep, authoritative", False),
    ("en-US-GuyNeural", "Guy", "Male · energetic narrator", False),
    ("en-US-EricNeural", "Eric", "Male · clear, rational", False),
    ("en-US-RogerNeural", "Roger", "Male · lively", False),
    ("en-US-SteffanNeural", "Steffan", "Male · calm", False),
    ("en-US-AvaNeural", "Ava", "Female · expressive", False),
    ("en-US-EmmaNeural", "Emma", "Female · cheerful", False),
    ("en-US-JennyNeural", "Jenny", "Female · friendly", False),
    ("en-US-AriaNeural", "Aria", "Female · confident news", False),
    ("en-US-MichelleNeural", "Michelle", "Female · pleasant", False),
    ("en-US-AnaNeural", "Ana", "Young girl · cartoon", False),
    ("en-GB-RyanNeural", "Ryan (UK)", "Male · British, friendly storyteller", False),
    ("en-GB-ThomasNeural", "Thomas (UK)", "Male · British, calm", False),
    ("en-GB-SoniaNeural", "Sonia (UK)", "Female · British, warm", False),
]
# Studio voices: Kokoro-82M, runs offline on this computer. Apache-2.0 license = free for commercial use.
STUDIO_VOICES = [
    ("kokoro:am_michael", "Michael", "Male · calm documentary narrator"),
    ("kokoro:am_fenrir", "Fenrir", "Male · deep & dramatic"),
    ("kokoro:am_puck", "Puck", "Male · lively storyteller"),
    ("kokoro:am_onyx", "Onyx", "Male · low & serious"),
    ("kokoro:am_eric", "Eric", "Male · clear & steady"),
    ("kokoro:am_liam", "Liam", "Male · young & friendly"),
    ("kokoro:af_heart", "Heart", "Female · warm, best quality"),
    ("kokoro:af_bella", "Bella", "Female · expressive"),
    ("kokoro:af_nicole", "Nicole", "Female · soft & intimate"),
    ("kokoro:af_sarah", "Sarah", "Female · clear & bright"),
    ("kokoro:bm_george", "George (UK)", "Male · British, classic documentary"),
    ("kokoro:bm_fable", "Fable (UK)", "Male · British, storyteller"),
    ("kokoro:bm_lewis", "Lewis (UK)", "Male · British, deep"),
    ("kokoro:bm_daniel", "Daniel (UK)", "Male · British, calm"),
    ("kokoro:bf_emma", "Emma (UK)", "Female · British, warm narrator"),
    ("kokoro:bf_isabella", "Isabella (UK)", "Female · British, elegant"),
    ("kokoro:af_aoede", "Aoede", "Female · smooth & friendly"),
    ("kokoro:af_kore", "Kore", "Female · confident"),
    ("kokoro:af_nova", "Nova", "Female · bright, YouTube host"),
    ("kokoro:af_sky", "Sky", "Female · soft & airy"),
]
# Urdu (Pakistan): Microsoft neural voices via the same free edge-tts engine as Andrew HD (needs internet, no key)
URDU_VOICES = [
    ("ur-PK-AsadNeural", "Asad", "Male · Pakistani Urdu narrator"),
    ("ur-PK-UzmaNeural", "Uzma", "Female · Pakistani Urdu"),
]
VOICE_IDS = {v[0] for v in VOICES} | {v[0] for v in STUDIO_VOICES} | {v[0] for v in URDU_VOICES}

# (id, emoji, title, description, voice, rate %, pitch Hz, group, script tag)
PRESETS = [
    ("pro_michael", "🏛️", "Pro Narrator", "License-free · Michael", "kokoro:am_michael", 0, 0, "story", ""),
    ("pro_fenrir", "🎖️", "Epic Documentary", "License-free · deep Fenrir", "kokoro:am_fenrir", -4, 0, "story", ""),
    ("pro_heart", "🗽", "Female Pro Narrator", "License-free · Heart", "kokoro:af_heart", 0, 0, "story", ""),
    ("ur_asad", "🇵🇰", "Urdu Documentary", "Deep & calm · Asad", "ur-PK-AsadNeural", -6, -4, "story", ""),
    ("ur_uzma", "🇵🇰", "Urdu Female", "Clear · Uzma", "ur-PK-UzmaNeural", -3, 0, "story", ""),
    ("history", "📜", "History Storyteller", "Warm & gripping", "en-US-AndrewMultilingualNeural", -4, -2, "story", ""),
    ("mystery", "🕯️", "Dark History", "Slow, deep, suspense", "en-US-AndrewMultilingualNeural", -8, -5, "story", ""),
    ("docu", "🎬", "Documentary", "Serious & deep", "en-US-ChristopherNeural", -6, -3, "story", ""),
    ("facts", "⚡", "Fun Facts", "Fast & energetic", "en-US-BrianMultilingualNeural", 6, 0, "story", ""),
    ("female", "📖", "Female Storyteller", "Soft & expressive", "en-US-AvaMultilingualNeural", -3, -1, "story", ""),
    # friendly documentary — warm, conversational storytelling for English audiences
    ("fd_brian", "😊", "Friendly Storyteller", "Like a friend telling a story · Brian HD", "en-US-BrianMultilingualNeural", -3, 0, "friendly", ""),
    ("fd_andrew", "🌍", "Warm Guide", "Warm, curious explorer · Andrew HD", "en-US-AndrewMultilingualNeural", -2, 1, "friendly", ""),
    ("fd_ava", "☕", "Cozy Female Narrator", "Friendly & expressive · Ava HD", "en-US-AvaMultilingualNeural", -2, 1, "friendly", ""),
    ("fd_emma", "🌿", "Gentle Explainer", "Clear & kind · Emma HD", "en-US-EmmaMultilingualNeural", -3, 0, "friendly", ""),
    ("fd_ryan", "🇬🇧", "British Storyteller", "Friendly UK narrator · Ryan", "en-GB-RyanNeural", -4, 0, "friendly", ""),
    ("fd_puck", "✨", "Lively Storyteller", "License-free · Puck", "kokoro:am_puck", -3, 0, "friendly", ""),
    ("fd_liam", "🙂", "Young Friendly Host", "License-free · Liam", "kokoro:am_liam", -3, 0, "friendly", ""),
    ("fd_george", "🎩", "British Documentary", "License-free · George (UK)", "kokoro:bm_george", -4, 0, "friendly", ""),
    ("fd_fable", "📚", "British Storyteller Pro", "License-free · Fable (UK)", "kokoro:bm_fable", -3, 0, "friendly", ""),
    ("fd_bemma", "🫖", "British Female Narrator", "License-free · Emma (UK)", "kokoro:bf_emma", -3, 0, "friendly", ""),
    ("fd_aoede", "🎧", "Friendly Female Host", "License-free · Aoede", "kokoro:af_aoede", -2, 0, "friendly", ""),
    # cartoon characters — write "Pip: Hello!" in the script to use one for that line
    ("narrator", "👩‍🏫", "Kids Narrator", "Bright, friendly teacher", "en-US-AvaMultilingualNeural", 3, 6, "cartoon", "Narrator"),
    ("pip", "🐣", "Pip", "Cute little kid", "en-US-AnaNeural", 6, 8, "cartoon", "Pip"),
    ("pop", "🐰", "Pop", "Happy, bubbly bunny", "en-US-AvaNeural", 10, 28, "cartoon", "Pop"),
    ("mouse", "🐭", "Squeaky Mouse", "Tiny & squeaky", "en-US-AnaNeural", 14, 40, "cartoon", "Mouse"),
    ("bear", "🐻", "Big Bear", "Deep, slow, cuddly", "en-US-ChristopherNeural", -12, -30, "cartoon", "Bear"),
    ("fox", "🦊", "Silly Fox", "Playful & bouncy", "en-US-BrianNeural", 10, 22, "cartoon", "Fox"),
    ("fairy", "🧚", "Fairy", "Sweet & sparkly", "en-US-JennyNeural", 4, 32, "cartoon", "Fairy"),
    ("owl", "🦉", "Wise Owl", "Old & wise", "en-US-RogerNeural", -10, -16, "cartoon", "Owl"),
]
TAGS = {}
for _p in PRESETS:
    if _p[8]:
        TAGS[_p[8].lower()] = (_p[4], _p[5], _p[6])
        TAGS[_p[2].lower()] = (_p[4], _p[5], _p[6])
TAG_RE = re.compile(r"^\s*([A-Za-z][A-Za-z ]{0,20}?)\s*:\s*(.+)$")

# edge-tts returns 24 kHz / 48 kbps mono MP3 (MPEG-2 Layer III): 144-byte frames, 24 ms each.
FRAME_BYTES, FRAME_SEC = 144, 0.024
SILENT_FRAME = bytes([0xFF, 0xF3, 0x64, 0xC0]) + bytes(140)
TICKS = 10_000_000

JOBS = {}
JOBS_LOCK = threading.Lock()


# ---------------- text helpers ----------------
def ticks_to_srt(t):
    ms = int(t / 10_000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def build_srt(words):
    lines = []
    for i in range(0, len(words), WORDS_PER_CAPTION):
        g = words[i : i + WORDS_PER_CAPTION]
        start, end = g[0]["offset"], g[-1]["offset"] + g[-1]["duration"]
        lines.append(f"{len(lines)+1}\n{ticks_to_srt(start)} --> {ticks_to_srt(end)}\n{' '.join(w['text'] for w in g)}\n")
    return "\n".join(lines)


def _split_long(s):
    if len(s) <= MAX_PIECE:
        return [s]
    parts, cur = [], ""
    for piece in re.split(r"(?<=[,;:—\-،؛])\s+", s):
        if len(cur) + len(piece) + 1 > MAX_PIECE and cur:
            parts.append(cur)
            cur = piece
        else:
            cur = f"{cur} {piece}".strip()
    if cur:
        parts.append(cur)
    out = []
    for p in parts:  # still too long (no commas): hard-split on spaces
        while len(p) > MAX_PIECE:
            cut = p.rfind(" ", 0, MAX_PIECE)
            cut = cut if cut > 0 else MAX_PIECE
            out.append(p[:cut])
            p = p[cut:].strip()
        if p:
            out.append(p)
    return out


def split_script(text, story):
    """-> list of (sentence, pause_after_seconds, character_spec or None).
    A line like "Bear: Hello!" is spoken in that character's voice."""
    out = []
    paras = [p.strip() for p in re.split(r"\n+", text) if p.strip()]
    for pi, para in enumerate(paras):
        spec = None
        m = TAG_RE.match(para)
        if m and m.group(1).strip().lower() in TAGS:
            spec, para = TAGS[m.group(1).strip().lower()], m.group(2).strip()
        sents = [s.strip() for s in re.split(r"(?<=[.!?…۔؟])\s+", para) if s.strip()]
        for si, s in enumerate(sents):
            pieces = _split_long(s)
            for k, piece in enumerate(pieces):
                if k < len(pieces) - 1:
                    pause = 0.18
                elif not story:
                    pause = 0.5 if (si == len(sents) - 1 and pi < len(paras) - 1) else 0.22
                elif si == len(sents) - 1 and pi < len(paras) - 1:
                    pause = 0.75
                elif piece.endswith(("?", "؟")):
                    pause = 0.55
                elif piece.endswith("!"):
                    pause = 0.4
                elif len(piece.split()) <= 4:
                    pause = 0.6
                else:
                    pause = 0.38
                if spec and k == len(pieces) - 1 and si == len(sents) - 1:
                    pause = max(pause, 0.45)  # small beat when the speaker changes
                out.append((piece, pause, spec))
    return out


def _restore_punct(words, sentence):
    toks = sentence.split()
    norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
    j = 0
    for w in words:
        nw = norm(w["text"])
        for k in range(j, min(j + 4, len(toks))):
            if nw and norm(toks[k]) == nw:
                w["text"] = toks[k]
                j = k + 1
                break
    return words


def _trim(chunk, words, lead=0.06, tail=0.12):
    n = len(chunk) // FRAME_BYTES
    if not words or n < 4 or len(chunk) % FRAME_BYTES or chunk[:2] != SILENT_FRAME[:2]:
        return chunk, 0.0
    start = words[0]["offset"] / TICKS
    end = (words[-1]["offset"] + words[-1]["duration"]) / TICKS
    f0 = max(0, int((start - lead) / FRAME_SEC))
    f1 = min(n, int((end + tail) / FRAME_SEC) + 1)
    if f1 <= f0:
        return chunk, 0.0
    return chunk[f0 * FRAME_BYTES : f1 * FRAME_BYTES], f0 * FRAME_SEC


def silence(sec):
    return SILENT_FRAME * max(1, round(sec / FRAME_SEC))


def safe_name(s):
    s = re.sub(r"^\s*[A-Za-z ]{1,20}:\s*", "", s)
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")
    return (s[:30] or "voiceover").lower()


# ---------------- studio voices (Kokoro, offline) ----------------
MODEL_DIR = os.path.join(HERE, "models")
KOKORO_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}
KOKORO = {"state": "checking", "pct": 0, "error": ""}
_kokoro_model = None
_kokoro_lock = threading.Lock()
try:
    import numpy as _np
    import lameenc as _lameenc
    from kokoro_onnx import Kokoro as _Kokoro
    _KOKORO_OK = True
except Exception as _e:  # packages missing (old setup) → studio voices just show as unavailable
    _KOKORO_OK = False
    KOKORO.update(state="unavailable", error=str(_e))


def _kokoro_files_ready():
    return all(os.path.isfile(os.path.join(MODEL_DIR, f)) for f in KOKORO_FILES)


def kokoro_download():
    """Download the studio voice model once (~350 MB) with progress for the UI."""
    if not _KOKORO_OK or KOKORO["state"] in ("downloading", "ready"):
        return
    if _kokoro_files_ready():
        KOKORO.update(state="ready", pct=100)
        return
    KOKORO.update(state="downloading", pct=0, error="")

    def work():
        import ssl
        import urllib.request
        try:
            import certifi
            ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            ctx = ssl.create_default_context()
        try:
            os.makedirs(MODEL_DIR, exist_ok=True)
            sizes = {"kokoro-v1.0.onnx": 325532387, "voices-v1.0.bin": 28214398}
            total, got = sum(sizes.values()), 0
            for name, url in KOKORO_FILES.items():
                dest = os.path.join(MODEL_DIR, name)
                if os.path.isfile(dest):
                    got += os.path.getsize(dest)
                    continue
                part = dest + ".part"
                with urllib.request.urlopen(url, context=ctx, timeout=60) as r, open(part, "wb") as f:
                    while True:
                        buf = r.read(1 << 20)
                        if not buf:
                            break
                        f.write(buf)
                        got += len(buf)
                        KOKORO["pct"] = min(99, int(got * 100 / total))
                os.replace(part, dest)
            KOKORO.update(state="ready", pct=100)
        except Exception as e:
            KOKORO.update(state="error", error=str(e))

    threading.Thread(target=work, daemon=True).start()


def _get_kokoro():
    global _kokoro_model
    if _kokoro_model is None:
        _kokoro_model = _Kokoro(os.path.join(MODEL_DIR, "kokoro-v1.0.onnx"), os.path.join(MODEL_DIR, "voices-v1.0.bin"))
    return _kokoro_model


def _kokoro_synth(text, voice, rate, volume):
    """-> (mp3 bytes in the same 24 kHz/48 kbps format as the online voices, estimated word timings)"""
    speed = max(0.5, min(2.0, 1 + int(rate[:-1]) / 100))
    gain = max(0.0, 1 + int(volume[:-1]) / 100)
    with _kokoro_lock:  # one at a time: the model already uses all CPU cores
        samples, sr = _get_kokoro().create(text, voice=voice.split(":", 1)[1], speed=speed, lang=("en-gb" if voice.split(":", 1)[1].startswith("b") else "en-us"))
    samples = _np.clip(_np.asarray(samples, dtype=_np.float32) * gain, -1, 1)
    enc = _lameenc.Encoder()
    enc.set_bit_rate(48)
    enc.set_in_sample_rate(sr)
    enc.set_channels(1)
    enc.set_quality(2)
    mp3 = bytes(enc.encode((samples * 32767).astype(_np.int16).tobytes()) + enc.flush())
    # word timings (for captions): spread words over the voiced part, by length
    loud = _np.nonzero(_np.abs(samples) > 0.02)[0]
    start = (loud[0] / sr) if len(loud) else 0.0
    end = (loud[-1] / sr) if len(loud) else len(samples) / sr
    toks = text.split()
    weights = [len(t) + 2 for t in toks]
    total, t, words = sum(weights) or 1, start, []
    for tok, w in zip(toks, weights):
        d = (end - start) * w / total
        words.append({"text": tok, "offset": int(t * TICKS), "duration": int(d * 0.9 * TICKS)})
        t += d
    return mp3, words


# ---------------- Urdu pronunciation (Nov 26, 2026) ----------------
# 1) Fixes "look-alike" letters typed from Arabic/Persian keyboards or copied from the web
#    (ي ك ه ى ة ...), which make Asad/Uzma mispronounce words.
# 2) Keeps your airab (zabar/zer/pesh/shadd/jazm/tanween/khari zabar) and cleans them up
#    (removes doubled marks, stray spaces/tatweel between letter and mark) so the voice reads them.
# 3) Your own fix list: urdu-talaffuz.txt  (word = how it should be read). Reloaded on every job.
import unicodedata

URDU_DICT_FILE = os.path.join(HERE, "urdu-talaffuz.txt")
_UR_MAP = {
    "ي": "ی",  # ي Arabic yeh      -> ی
    "ى": "ی",  # ى alef maksura    -> ی
    "ې": "ی",  # ې                 -> ی
    "ك": "ک",  # ك Arabic kaf      -> ک
    "ڪ": "ک",  # ڪ                 -> ک
    "ه": "ہ",  # ه Arabic heh      -> ہ
    "ە": "ہ",  # ە                 -> ہ
    "ة": "ۃ",  # ة                 -> ۃ
    "أ": "أ",  # أ (kept as alef + hamza mark)
    "ـ": "",        # ـ tatweel
    "​": "", "‍": "", "‎": "", "‏": "", "﻿": "", "­": "",
    "‌": " ",        # ZWNJ: compound parts (اسلام‌آباد) -> separate words, read clearly
    "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
    "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
    "۰": "0",
    "۱": "1",
    "۲": "2",
    "۳": "3",
    "۴": "4",
    "۵": "5",
    "۶": "6",
    "۷": "7",
    "۸": "8",
    "۹": "9",
}
_UR_TRANS = str.maketrans(_UR_MAP)
# airab / combining marks used in Urdu
_UR_MARKS = "ًٌٍَُِّْٰٕٖٓٔٗ٘"
_UR_DIAC_RE = re.compile(f"[{_UR_MARKS}]")


def urdu_normalize(text):
    text = unicodedata.normalize("NFC", text)
    # presentation-form letters (ﻙ ﯾ ...) -> normal letters, without touching anything else
    text = "".join(unicodedata.normalize("NFKC", ch) if "ﭐ" <= ch <= "ﻼ" else ch for ch in text)
    text = text.translate(_UR_TRANS)
    text = re.sub(f"[  ]+(?=[{_UR_MARKS}])", "", text)       # space typed before a mark
    text = re.sub(f"([{_UR_MARKS}])\\1+", r"\1", text)              # doubled marks: ََ -> َ
    text = unicodedata.normalize("NFC", text)
    return text


def _load_urdu_dict():
    pairs = []
    try:
        with open(URDU_DICT_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.split("#", 1)[0].strip()
                if "=" not in line:
                    continue
                a, b = (urdu_normalize(x.strip()) for x in line.split("=", 1))
                if a and b and a != b:
                    pairs.append((a, b))
    except FileNotFoundError:
        pass
    pairs.sort(key=lambda x: -len(x[0]))  # longer phrases first
    return pairs


_UR_WORD_EDGE = "[\\s،؛؟۔\\.,!?:;\"'()\\[\\]«»“”‘’\\-—]"


def urdu_apply_dict(text, pairs):
    """Replace whole words/phrases only, exactly as written. A word that you wrote WITH
    airab in the script is never replaced by a no-airab entry — your airab win."""
    for a, b in pairs:
        core = re.escape(a)
        text = re.sub(f"(?:(?<={_UR_WORD_EDGE})|^){core}(?={_UR_WORD_EDGE}|$)", b, text)
    return text


# Airab that the voice ignores are turned into letters it DOES read (spoken text only;
# captions keep your original spelling).
_UR_PUNCT = "،؛؟۔.,!?:;\"'()[]«»“”‘’-—"


def _ur_word_rules(w, last):
    core = w.rstrip(_UR_PUNCT)
    tail = w[len(core):]
    c = core
    # do zabar (tanween): فوراً -> فورن ، تقریباً -> تقریبن
    c = re.sub("ا?ً$", "ن", c)
    c = re.sub("ًا$", "ن", c)
    # khari zabar: عیسیٰ -> عیسا ، اعلیٰ -> اعلا ، زکوٰۃ -> زکاۃ ، رحمٰن -> رحمان
    c = re.sub("[یو]ٰ", "ا", c)
    c = re.sub("([^ا\\s])ٰ", "\\1ا", c)
    # izafat ka zer at the end of a word (not the last word): سلطنتِ عثمانیہ -> سلطنتے عثمانیہ
    if not last and not tail:
        if c.endswith("ہِ") or c.endswith("هِ"):
            c = c[:-2] + "ۂ"           # قلعہِ -> قلعۂ
        elif c.endswith("ِ") and len(c) > 2 and not c.endswith("یِ"):
            c = c[:-1] + "ے"           # zer -> ے
    return c + tail


# Years the Urdu way: 1980 -> "19 سو 80" (unnees sau assi), 2024 -> "2 ہزار 24".
# Numbers stay as digits so the voice says each part correctly. 1961-1969 / 1961-69 -> "... سے ...".
# 1947ء -> ء is silent;  1453ھ -> "ہجری".
_UR_YEAR_RE = re.compile(r"(?<![\d.,/:])(1\d{3}|20\d{2})(?![\d.,/:%])")


def _ur_year(y):
    n = int(y)
    if n >= 2000:
        r = n - 2000
        return "2 ہزار" + (f" {r}" if r else "")
    if 1000 <= n < 1100:
        r = n - 1000
        return "1 ہزار" + (f" {r}" if r else "")
    h, r = divmod(n, 100)
    return f"{h} سو" + (f" {r}" if r else "")


def urdu_years(text, seqs):
    def rng(m):
        a, b = m.group(1), m.group(2)
        if len(b) == 2:
            b = a[:2] + b
        return f"{a} سے {b}"
    text = re.sub(r"(?<!\d)(1\d{3}|20\d{2})\s*[-–—]\s*(\d{4}|\d{2})(?!\d)", rng, text)
    text = re.sub(r"(\d)\s*ء", r"\1", text)
    text = re.sub(r"(\d)\s*ھ(?=[\s۔،.,!?؟]|$)", r"\1 ہجری", text)

    def one(m):
        spoken = _ur_year(m.group(1))
        seqs[tuple(spoken.split())] = m.group(1)
        return spoken
    return _UR_YEAR_RE.sub(one, text)


def urdu_speech(text, pairs, back):
    """Text sent to Asad/Uzma: your fix list first, then the airab rules."""
    for a, b in pairs:
        if len(a.split()) == 1 and len(b.split()) == 1:
            back[b] = a
    text = urdu_apply_dict(text, pairs)
    text = urdu_years(text, back.setdefault("__seqs__", {}))
    text = re.sub("(?<=[\u0600-\u06FF])(?=آباد)", " ", text)   # حیدرآباد -> حیدر آباد
    toks = text.split(" ")
    out = []
    for i, t in enumerate(toks):
        n = _ur_word_rules(t, i == len(toks) - 1) if t else t
        if n != t:
            back[n.rstrip(_UR_PUNCT)] = back.get(t.rstrip(_UR_PUNCT), t.rstrip(_UR_PUNCT))
        out.append(n)
    return " ".join(out)


def _urdu_caption_fix(words, back):
    """Captions should show your original word, not the respelling."""
    seqs = back.get("__seqs__", {})
    if seqs:  # "19","سو","80" -> one caption word "1980"
        out, i = [], 0
        while i < len(words):
            for n in (3, 2):
                key = tuple(w["text"] for w in words[i:i + n])
                if len(key) == n and key in seqs:
                    m = dict(words[i])
                    m["text"] = seqs[key]
                    m["duration"] = words[i + n - 1]["offset"] + words[i + n - 1]["duration"] - m["offset"]
                    out.append(m)
                    i += n
                    break
            else:
                out.append(words[i])
                i += 1
        words = out
    for w in words:
        k = w["text"].strip(_UR_PUNCT)
        if k in back:
            w["text"] = w["text"].replace(k, back[k])
    return words


_URDU_DICT_TEMPLATE = """# Urdu talaffuz (pronunciation) fixes for Voiceover Studio
# ----------------------------------------------------------
# Har line:   script wala lafz = jaise bolna hai
# Left side wohi lafz likho jo script mein hai; right side mein woh spelling likho jo
# Asad/Uzma sahi parhte hain (airab laga kar, ya aawaz ke hisaab se spelling badal kar).
# Captions (SRT) mein aapka original lafz hi aayega.
# Script mein jis lafz par aapne khud airab lagaye hon, woh is list se nahi badlega — wahi airab parhe jayenge.
# File save karo — agla VO khud naya list use karega (Studio restart ki zaroorat nahi).
# '#' se shuru hone wali lines ignore hoti hain.
#
# Misaal (examples — '#' hata kar use karo):
# ملک = مُلک
# قسطنطنیہ = قُسطُنطُنیہ
# عثمانی = عُثمانی
"""

# ---------------- synthesis ----------------
async def _stream(text, voice, rate, pitch, volume):
    if voice.startswith("kokoro:"):
        if KOKORO["state"] != "ready":
            raise RuntimeError("Studio voices are not installed yet — wait for the download to finish")
        return await asyncio.get_running_loop().run_in_executor(None, _kokoro_synth, text, voice, rate, volume)
    kw = dict(rate=rate, pitch=pitch, volume=volume)
    try:
        comm = edge_tts.Communicate(text, voice, boundary="WordBoundary", **kw)
    except TypeError:
        comm = edge_tts.Communicate(text, voice, **kw)
    audio, words = bytearray(), []
    async for c in comm.stream():
        if c["type"] == "audio":
            audio += c["data"]
        elif c["type"] == "WordBoundary":
            words.append(c)
    if not audio:
        raise RuntimeError("no audio received")
    return bytes(audio), words


async def run_job(job, text, voice, rate, pitch, volume, story):
    ur_pairs = None
    if voice.startswith("ur-"):
        text = urdu_normalize(text)
        ur_pairs = _load_urdu_dict()
    parts = split_script(text, story)
    ur_back = {}
    spoken = [urdu_speech(p[0], ur_pairs, ur_back) if ur_pairs is not None else p[0] for p in parts]
    job["total"] = len(parts)
    rnd = random.Random(len(text))
    base = int(re.match(r"[+-]?\d+", rate).group())
    rates, voices, pitches = [], [], []
    for s, _, spec in parts:
        b = spec[1] if spec else base
        r = b + (rnd.choice([-3, -2, -1, 0, 0, 1, 2]) if story else 0) + (2 if story and s.endswith("?") else 0)
        rates.append(f"{max(-90, min(100, r)):+d}%")
        voices.append(spec[0] if spec else voice)
        pitches.append(f"{spec[2]:+d}Hz" if spec else pitch)

    results = [None] * len(parts)
    sem = asyncio.Semaphore(PARALLEL)

    async def one(i):
        async with sem:
            last = None
            for attempt in range(RETRIES):
                try:
                    results[i] = await _stream(spoken[i], voices[i], rates[i], pitches[i], volume)
                    break
                except Exception as e:  # network hiccup / throttling: wait and retry
                    last = e
                    await asyncio.sleep(1.5 * (attempt + 1))
            else:
                raise RuntimeError(f"Sentence {i+1} failed after {RETRIES} tries: {last}")
            job["done"] += 1

    await asyncio.gather(*(one(i) for i in range(len(parts))))

    audio, all_words, t = bytearray(), [], 0.0
    for i, ((sent, pause, _), (chunk, words)) in enumerate(zip(parts, results)):
        chunk, cut = _trim(chunk, words)
        if ur_pairs is not None:
            words = _urdu_caption_fix(words, ur_back)
        for w in _restore_punct(words, sent):
            w = dict(w)
            w["offset"] += int((t - cut) * TICKS)
            all_words.append(w)
        audio += chunk
        t += len(chunk) / FRAME_BYTES * FRAME_SEC
        if i < len(parts) - 1:
            gap = silence(pause + (rnd.uniform(-0.05, 0.08) if story else 0))
            audio += gap
            t += len(gap) / FRAME_BYTES * FRAME_SEC
    return bytes(audio), (build_srt(all_words) if all_words else ""), t


def job_thread(job_id, body):
    job = JOBS[job_id]
    try:
        audio, srt, secs = asyncio.run(run_job(job, body["text"], body["voice"], body["rate"],
                                               body["pitch"], body["volume"], body["story"]))
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        v = body["voice"]
        vname = v.split("_", 1)[1] if v.startswith("kokoro:") else v.split("-")[2].replace("MultilingualNeural", "HD").replace("Neural", "").lower()
        if any(p[2] for p in split_script(body["text"], False)):
            vname = "cartoon"
        base = f"{stamp}_{vname}_{safe_name(body['text'])}"
        with open(os.path.join(OUT_DIR, base + ".mp3"), "wb") as f:
            f.write(audio)
        if srt:
            with open(os.path.join(OUT_DIR, base + ".srt"), "w", encoding="utf-8") as f:
                f.write(srt)
        job.update(status="done", mp3=base + ".mp3", srt=(base + ".srt") if srt else "", seconds=round(secs, 1))
    except Exception as e:
        job.update(status="error", error=str(e))


def list_outputs():
    items = []
    for f in os.listdir(OUT_DIR):
        if f.endswith(".mp3"):
            p = os.path.join(OUT_DIR, f)
            srt = f[:-4] + ".srt"
            items.append({
                "mp3": f,
                "srt": srt if os.path.exists(os.path.join(OUT_DIR, srt)) else "",
                "seconds": round(os.path.getsize(p) / FRAME_BYTES * FRAME_SEC, 1),
                "mtime": os.path.getmtime(p),
            })
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return items[:30]


# ---------------- web page ----------------
PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Voiceover Studio</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root{
  --bg:#0b0d17;--bg2:#12152a;--card:rgba(255,255,255,.045);--card2:rgba(255,255,255,.07);
  --line:rgba(255,255,255,.09);--text:#eef0ff;--muted:#9aa0c3;--dim:#6b7196;
  --a1:#ff5f6d;--a2:#ffc371;--a3:#8b5cf6;--ok:#34d399;--err:#ff7b8a;
  --grad:linear-gradient(135deg,var(--a1),var(--a2));
}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;color:var(--text);font:15px/1.55 "Plus Jakarta Sans",system-ui,-apple-system,sans-serif;
  background:radial-gradient(1200px 600px at 10% -10%,rgba(139,92,246,.25),transparent 60%),
             radial-gradient(900px 500px at 110% 10%,rgba(255,95,109,.18),transparent 60%),var(--bg);}
.wrap{max-width:1180px;margin:0 auto;padding:28px 20px 70px}
header{display:flex;align-items:center;gap:14px;margin-bottom:26px;flex-wrap:wrap}
.logo{width:48px;height:48px;border-radius:14px;background:var(--grad);display:grid;place-items:center;box-shadow:0 10px 30px rgba(255,95,109,.35)}
.logo svg{width:24px;height:24px}
h1{margin:0;font-size:24px;font-weight:800;letter-spacing:-.02em}
.sub{margin:0;color:var(--muted);font-size:14px}
.badges{margin-left:auto;display:flex;gap:8px;flex-wrap:wrap}
.badge{font-size:12px;font-weight:600;padding:6px 12px;border-radius:999px;background:var(--card2);border:1px solid var(--line);color:var(--muted)}
.badge b{color:var(--ok)}
.grid{display:grid;grid-template-columns:1.35fr 1fr;gap:20px}
@media(max-width:900px){.grid{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:22px;padding:22px;backdrop-filter:blur(12px)}
.card h2{margin:0 0 14px;font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);font-weight:700;display:flex;align-items:center;gap:8px}
textarea{width:100%;min-height:330px;resize:vertical;background:rgba(0,0,0,.25);color:var(--text);border:1px solid var(--line);
  border-radius:16px;padding:16px;font:16px/1.7 "Plus Jakarta Sans",system-ui,sans-serif;outline:none;transition:border .2s}
textarea:focus{border-color:rgba(255,195,113,.5)}
.stats{display:flex;gap:10px;flex-wrap:wrap;margin-top:12px}
.stat{background:rgba(0,0,0,.2);border:1px solid var(--line);border-radius:12px;padding:8px 12px;font-size:13px;color:var(--muted)}
.stat b{color:var(--text);font-weight:700}
.tools{display:flex;gap:8px;margin-top:12px;flex-wrap:wrap}
.chip{border:1px solid var(--line);background:var(--card2);color:var(--muted);font:600 13px inherit;font-family:inherit;padding:8px 12px;border-radius:10px;cursor:pointer;transition:.15s}
.chip:hover{color:var(--text);border-color:rgba(255,255,255,.2)}
.presets{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px}
.preset{border:1px solid var(--line);background:rgba(0,0,0,.2);border-radius:14px;padding:12px;cursor:pointer;text-align:left;color:var(--text);font-family:inherit;transition:.15s}
.preset:hover{border-color:rgba(255,255,255,.22);transform:translateY(-1px)}
.preset.on{border-color:transparent;background:linear-gradient(rgba(20,22,40,.92),rgba(20,22,40,.92)) padding-box,var(--grad) border-box;border:1.5px solid transparent}
.tabs{display:flex;gap:6px;margin-bottom:12px;background:rgba(0,0,0,.25);padding:5px;border-radius:14px;border:1px solid var(--line)}
.tab{flex:1;border:0;background:transparent;color:var(--muted);font:700 13px inherit;font-family:inherit;padding:10px;border-radius:10px;cursor:pointer}
.tab.on{background:var(--card2);color:var(--text);box-shadow:0 2px 10px rgba(0,0,0,.3)}
.cast{display:none;margin-top:12px;padding:14px;border-radius:14px;background:rgba(139,92,246,.1);border:1px solid rgba(139,92,246,.3);font-size:13px;color:var(--muted)}
.cast.on{display:block}.cast b{color:var(--text)}
.cast code{display:block;margin:8px 0;padding:10px 12px;border-radius:10px;background:rgba(0,0,0,.3);color:#ffd9a8;font:12.5px/1.7 ui-monospace,Menlo,monospace}
.tags{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 10px}
.tagc{font-size:12px;font-weight:700;padding:5px 9px;border-radius:8px;background:rgba(0,0,0,.3);border:1px solid var(--line);color:var(--text);cursor:pointer}
.tagc:hover{border-color:rgba(255,195,113,.5)}
.preset .e{font-size:20px}.preset .t{font-weight:700;font-size:14px;margin-top:4px}.preset .d{color:var(--dim);font-size:12px}
label.l{display:block;font-weight:600;font-size:13px;color:var(--muted);margin:18px 0 8px}
select{width:100%;appearance:none;background:rgba(0,0,0,.25) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8'%3E%3Cpath d='M1 1l5 5 5-5' stroke='%239aa0c3' stroke-width='2' fill='none'/%3E%3C/svg%3E") no-repeat right 14px center;
  color:var(--text);border:1px solid var(--line);border-radius:12px;padding:12px 14px;font:600 14px inherit;font-family:inherit;outline:none}
select option,select optgroup{background:#161a31}
.voice-row{display:flex;gap:8px}.voice-row select{flex:1}
.icon-btn{flex:none;width:46px;border-radius:12px;border:1px solid var(--line);background:var(--card2);color:var(--text);cursor:pointer;display:grid;place-items:center}
.icon-btn:hover{border-color:rgba(255,195,113,.5)}
.sliders{display:grid;grid-template-columns:1fr 1fr 1fr;gap:14px;margin-top:6px}
.sl span{display:flex;justify-content:space-between;font-size:12px;color:var(--muted);font-weight:600;margin-bottom:6px}.sl span b{color:var(--text)}
input[type=range]{-webkit-appearance:none;width:100%;height:6px;border-radius:99px;background:rgba(255,255,255,.1);outline:none}
input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:18px;height:18px;border-radius:50%;background:var(--grad);border:3px solid #1b1f38;box-shadow:0 0 0 1px rgba(255,255,255,.2);cursor:pointer}
input[type=range]::-moz-range-thumb{width:16px;height:16px;border-radius:50%;background:#ffb070;border:2px solid #1b1f38}
.toggle{display:flex;align-items:center;gap:12px;margin-top:18px;padding:14px;border-radius:14px;background:rgba(0,0,0,.2);border:1px solid var(--line);cursor:pointer}
.toggle input{display:none}
.sw{width:44px;height:26px;border-radius:99px;background:rgba(255,255,255,.15);position:relative;flex:none;transition:.2s}
.sw:after{content:"";position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;background:#fff;transition:.2s}
.toggle input:checked+.sw{background:var(--grad)}.toggle input:checked+.sw:after{left:21px}
.toggle .tt{font-weight:700;font-size:14px}.toggle .td{font-size:12px;color:var(--dim)}
.go{width:100%;margin-top:20px;border:0;border-radius:16px;padding:17px;font:800 16px inherit;font-family:inherit;color:#1a1020;
  background:var(--grad);cursor:pointer;box-shadow:0 12px 30px rgba(255,95,109,.35);transition:.15s;display:flex;align-items:center;justify-content:center;gap:10px}
.go:hover{transform:translateY(-1px);box-shadow:0 16px 36px rgba(255,95,109,.45)}
.go:disabled{opacity:.6;cursor:wait;transform:none}
.kbd{font-size:11px;opacity:.7;font-weight:600}
.status{margin-top:18px;display:none}
.status.on{display:block}
.bar{height:10px;border-radius:99px;background:rgba(255,255,255,.08);overflow:hidden}
.bar i{display:block;height:100%;width:0;background:var(--grad);border-radius:99px;transition:width .3s}
.status .row{display:flex;justify-content:space-between;align-items:center;margin-top:10px;font-size:13px;color:var(--muted)}
.wave{display:flex;gap:3px;align-items:center;height:22px}
.wave i{width:3px;height:6px;border-radius:3px;background:var(--a2);animation:w 1s ease-in-out infinite}
.wave i:nth-child(2){animation-delay:.1s}.wave i:nth-child(3){animation-delay:.2s}.wave i:nth-child(4){animation-delay:.3s}.wave i:nth-child(5){animation-delay:.4s}
@keyframes w{0%,100%{height:5px}50%{height:22px}}
.result{margin-top:18px;display:none;padding:18px;border-radius:18px;background:linear-gradient(135deg,rgba(52,211,153,.12),rgba(139,92,246,.1));border:1px solid rgba(52,211,153,.3)}
.result.on{display:block}
.result .h{font-weight:800;display:flex;align-items:center;gap:8px}
audio{width:100%;margin-top:12px;height:44px}
.btns{display:flex;gap:10px;margin-top:12px;flex-wrap:wrap}
.btn{display:inline-flex;align-items:center;gap:8px;text-decoration:none;color:var(--text);border:1px solid var(--line);background:var(--card2);padding:10px 14px;border-radius:12px;font-weight:700;font-size:13px;cursor:pointer;font-family:inherit}
.btn:hover{border-color:rgba(255,255,255,.25)}
.err{color:var(--err);font-weight:600;margin-top:12px}
.studio{display:none;margin-top:14px;padding:12px 14px;border-radius:14px;font-size:13px;color:var(--muted);background:rgba(52,211,153,.08);border:1px solid rgba(52,211,153,.28)}
.studio.on{display:block}.studio b{color:var(--text)}
.studio .bar{margin-top:8px;height:8px}
.lic{display:inline-block;font-size:11px;font-weight:800;color:#0b2a1e;background:var(--ok);border-radius:6px;padding:2px 7px;margin-left:6px}
.note{font-size:12px;color:var(--dim);margin-top:6px;display:none}.note.on{display:block}
.lib{margin-top:20px}
.item{transition:opacity .2s;display:grid;grid-template-columns:44px 1fr auto;gap:12px;align-items:center;padding:12px;border-radius:14px;border:1px solid var(--line);background:rgba(0,0,0,.18);margin-bottom:8px}
.play{width:44px;height:44px;border-radius:50%;border:0;background:var(--grad);cursor:pointer;display:grid;place-items:center;color:#1a1020}
.item .n{font-weight:700;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.item .m{font-size:12px;color:var(--dim)}
.item .a{display:flex;gap:6px}
.mini{font-size:12px;padding:7px 10px;border-radius:10px}
.del{color:var(--err)}.del:hover{border-color:rgba(255,123,138,.6);background:rgba(255,123,138,.12)}
.empty{color:var(--dim);font-size:14px;padding:10px 2px}
.lib-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}
.lib-head h2{margin:0}
footer{margin-top:26px;text-align:center;color:var(--dim);font-size:12px}
</style></head><body><div class="wrap">

<header>
  <div class="logo"><svg viewBox="0 0 24 24" fill="none" stroke="#1a1020" stroke-width="2.4" stroke-linecap="round"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5M8 22h8"/></svg></div>
  <div><h1>Voiceover Studio</h1><p class="sub">Human-like American voices for stories, history & kids cartoons</p></div>
  <div class="badges"><span class="badge"><b>●</b> Unlimited length</span><span class="badge">🇺🇸 US English</span><span class="badge">Free forever</span></div>
</header>

<div class="grid">
  <div class="card">
    <h2>✍️ Your script</h2>
    <textarea id="text" dir="auto" placeholder="Paste your story here...

Tip: short sentences sound best. Start a new line for each new scene. Use '...' for a dramatic pause."></textarea>
    <div class="stats">
      <div class="stat"><b id="sW">0</b> words</div>
      <div class="stat"><b id="sC">0</b> characters</div>
      <div class="stat">≈ <b id="sD">0:00</b> audio</div>
      <div class="stat" id="sHint">Shorts: under 60 sec is best</div>
    </div>
    <div class="tools">
      <button class="chip" id="sample">📜 Load sample story</button>
      <button class="chip" id="clear">🗑️ Clear</button>
    </div>

    <div class="lib">
      <div class="lib-head"><h2>🎧 Your library</h2><button class="btn mini" id="folder">📂 Open folder</button></div>
      <div id="lib"></div>
    </div>
  </div>

  <div class="card">
    <h2>🎙️ Voice & style</h2>
    <div class="tabs"><button class="tab" data-g="story">📜 Story & History</button><button class="tab" data-g="friendly">😊 Friendly Docu</button><button class="tab" data-g="cartoon">🎨 Cartoon & Kids</button></div>
    <div class="presets" id="presets"></div>
    <div class="cast" id="cast">
      <b>🎭 Make characters talk to each other</b>
      <div>Start a line with a character's name and a colon — that line is spoken in their voice:</div>
      <code>Pip: Hi Pop! Do you know why the sky is blue?<br>Pop: No! Tell me, tell me!<br>Owl: Ho ho! Let me explain...</code>
      <div class="tags" id="tags"></div>
      <button class="chip" id="cartoonSample">🐣 Load cartoon sample</button>
    </div>

    <div class="studio" id="studio"></div>
    <label class="l" for="voice">Voice</label>
    <div class="voice-row">
      <select id="voice">__OPTIONS__</select>
      <button class="icon-btn" id="preview" title="Preview this voice">▶</button>
    </div>

    <div class="sliders">
      <div class="sl"><span>Speed <b id="rateV"></b></span><input type="range" id="rate" min="-50" max="50" value="-4"></div>
      <div class="sl" id="pitchBox"><span>Pitch <b id="pitchV"></b></span><input type="range" id="pitch" min="-80" max="80" value="-2"></div>
      <div class="sl"><span>Volume <b id="volV"></b></span><input type="range" id="vol" min="-50" max="50" value="0"></div>
    </div>

    <div class="note" id="pitchNote">Studio voices don't support pitch — use Speed instead.</div>
    <label class="toggle"><input type="checkbox" id="story" checked><span class="sw"></span>
      <span><div class="tt">Storyteller mode</div><div class="td">Natural pauses & human pacing between sentences</div></span></label>

    <button class="go" id="go">✨ Generate voiceover <span class="kbd">⌘ + Enter</span></button>

    <div class="status" id="status">
      <div class="bar"><i id="barI"></i></div>
      <div class="row"><div class="wave"><i></i><i></i><i></i><i></i><i></i></div><span id="stTxt">Starting…</span></div>
    </div>
    <div class="err" id="err"></div>

    <div class="result" id="result">
      <div class="h">✅ Voiceover ready <span class="m" id="rDur" style="color:var(--muted);font-weight:600"></span></div>
      <audio id="player" controls></audio>
      <div class="btns" id="rBtns"></div>
    </div>
  </div>
</div>

<footer>Files are saved in the <b>output</b> folder · Captions (SRT) import into CapCut</footer>
</div>

<script>
const PRESETS = __PRESETS__;
const $ = id => document.getElementById(id);
const sign = (n,u) => (n>=0?"+":"")+n+u;
const fmt = s => { s=Math.round(s); return Math.floor(s/60)+":"+String(s%60).padStart(2,"0"); };
const store = { get(k){try{return localStorage.getItem(k)}catch(e){return null}}, set(k,v){try{localStorage.setItem(k,v)}catch(e){}} };
let preset = store.get("preset") ?? "history";
let group = store.get("group") || ((PRESETS.find(p=>p[0]===preset)||[])[7]) || "story";

function renderPresets(){
  document.querySelectorAll(".tab").forEach(t=>t.classList.toggle("on",t.dataset.g===group));
  $("cast").classList.toggle("on",group==="cartoon");
  $("presets").innerHTML = PRESETS.filter(p=>p[7]===group).map(p=>`<button class="preset ${p[0]===preset?"on":""}" data-id="${p[0]}">
    <div class="e">${p[1]}</div><div class="t">${p[2]}</div><div class="d">${p[3]}</div></button>`).join("");
  document.querySelectorAll(".preset").forEach(b=>b.onclick=()=>{preset=b.dataset.id;store.set("preset",preset);applyPreset();renderPresets();});
}
document.querySelectorAll(".tab").forEach(t=>t.onclick=()=>{group=t.dataset.g;store.set("group",group);renderPresets();});
$("tags").innerHTML = PRESETS.filter(p=>p[8]).map(p=>`<span class="tagc" data-t="${p[8]}" title="Insert">${p[1]} ${p[8]}:</span>`).join("");
document.querySelectorAll(".tagc").forEach(c=>c.onclick=()=>{const ta=$("text"),pos=ta.selectionStart,v=ta.value;
  const pre=(pos>0&&v[pos-1]!=="\n")?"\n":""; const ins=pre+c.dataset.t+": ";
  ta.value=v.slice(0,pos)+ins+v.slice(pos); ta.focus(); ta.selectionStart=ta.selectionEnd=pos+ins.length; sync();});
const CARTOON = `Narrator: Welcome to Pip Pop Pals! Today we're learning about the moon.
Pip: Pop, look up! Why is the moon so bright tonight?
Pop: Ooh, I don't know! Is it a giant night light?
Owl: Ho ho! Good guess, little ones. But the moon doesn't make its own light.
Pip: Wait... it doesn't?
Owl: No! The moon is like a mirror. It shines because sunlight bounces off it.
Pop: Wow! So the sun is lighting up the moon? That's so cool!
Narrator: That's right! Now you know why the moon glows. See you next time, Pals!`;
$("cartoonSample").onclick=()=>{$("text").value=CARTOON;sync();};
function applyPreset(){ const p=PRESETS.find(x=>x[0]===preset); if(!p) return;
  $("voice").value=p[4]; $("rate").value=p[5]; $("pitch").value=p[6]; sync(); if(typeof studioUI==="function") studioUI(); }
function sync(){
  $("rateV").textContent=sign(+$("rate").value,"%"); $("pitchV").textContent=sign(+$("pitch").value,"Hz"); $("volV").textContent=sign(+$("vol").value,"%");
  const t=$("text").value.trim(), w=(t.match(/\S+/g)||[]).length;
  $("sW").textContent=w.toLocaleString(); $("sC").textContent=t.length.toLocaleString();
  const sec=w/2.5/(1+ +$("rate").value/100)*($("story").checked?1.12:1);
  $("sD").textContent=fmt(sec);
  $("sHint").textContent = sec<=60 ? "✅ Perfect for Shorts" : sec<=180 ? "Shorts allow up to 3 min" : "🎬 Long-form video length";
  store.set("draft",$("text").value);
}
["rate","pitch","vol"].forEach(i=>$(i).addEventListener("input",()=>{preset="";store.set("preset","");renderPresets();sync();}));
$("voice").addEventListener("change",()=>{preset="";store.set("preset","");renderPresets();store.set("voice",$("voice").value);studioUI();});
let kstate={state:"checking"};
function studioUI(){
  const isK=$("voice").value.startsWith("kokoro:");
  $("pitchBox").style.opacity=isK?.35:1; $("pitch").disabled=isK; $("pitchNote").classList.toggle("on",isK);
  const b=$("studio"); let h="";
  if(kstate.state==="ready"){ if(isK) h=`<b>🏛️ Studio voice</b><span class="lic">LICENSE-FREE</span><div>Runs offline on your Mac · Apache 2.0 — safe for monetized videos.</div>`; }
  else if(kstate.state==="downloading"){ h=`<b>⬇️ Installing Studio voices… ${kstate.pct}%</b><div>One-time download (~350 MB). You can keep using the other voices.</div><div class="bar"><i style="width:${kstate.pct}%"></i></div>`; }
  else if(kstate.state==="missing"||kstate.state==="error"){ h=`<b>🏛️ Studio voices</b><span class="lic">LICENSE-FREE</span><div>${kstate.state==="error"?"Download failed: "+kstate.error+"<br>":""}Professional offline voices, free for commercial use. One-time download (~350 MB).</div><button class="chip" style="margin-top:8px" id="kdl">⬇️ Install Studio voices</button>`; }
  else if(kstate.state==="unavailable" && isK){ h=`<b>Studio voices need a quick update.</b><div>Close this tool and open it again from the Dock — it installs them automatically.</div>`; }
  b.innerHTML=h; b.classList.toggle("on",!!h);
  const k=$("kdl"); if(k) k.onclick=async()=>{await fetch("/kokoro-download",{method:"POST"}); pollK();};
}
async function pollK(){ try{ kstate=await (await fetch("/kokoro-status")).json(); }catch(e){} studioUI();
  if(kstate.state==="downloading"||kstate.state==="checking") setTimeout(pollK,1500); }
["text","story"].forEach(i=>$(i).addEventListener("input",sync));
$("story").addEventListener("change",sync);

const SAMPLE = `In 1518, in the city of Strasbourg, a woman stepped into the street... and started to dance.

She didn't stop. Not for hours. Not for days.

Within a week, dozens of people had joined her. By the end of the month, hundreds were dancing, day and night. Some collapsed from exhaustion. Some never got up again.

Doctors blamed "hot blood." So the city built a stage... and hired musicians to keep them dancing.

It only made it worse.

To this day, nobody knows exactly why it happened. Was it poison? Mass panic? Or something else entirely?

History calls it... the Dancing Plague.`;
$("sample").onclick=()=>{$("text").value=SAMPLE;sync();};
$("clear").onclick=()=>{$("text").value="";sync();$("text").focus();};

async function generate(text, isPreview){
  $("err").textContent=""; $("result").classList.remove("on");
  $("go").disabled=true; $("preview").disabled=true;
  $("status").classList.add("on"); $("barI").style.width="3%"; $("stTxt").textContent="Starting…";
  try{
    const r=await fetch("/generate",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({text,voice:$("voice").value,rate:sign(+$("rate").value,"%"),pitch:sign(+$("pitch").value,"Hz"),
        volume:sign(+$("vol").value,"%"),story:$("story").checked})});
    const d=await r.json(); if(!r.ok) throw new Error(d.error||"Failed");
    let job;
    while(true){
      await new Promise(res=>setTimeout(res,600));
      job=await (await fetch("/status?id="+d.id)).json();
      const pct = job.total ? Math.max(3, Math.round(job.done/job.total*100)) : 3;
      $("barI").style.width=pct+"%";
      $("stTxt").textContent = job.total ? `Generating… ${job.done} / ${job.total} sentences` : "Preparing…";
      if(job.status!=="running") break;
    }
    if(job.status==="error") throw new Error(job.error);
    $("barI").style.width="100%";
    const url="/file/"+encodeURIComponent(job.mp3);
    $("player").src=url; $("player").play().catch(()=>{});
    $("rDur").textContent="· "+fmt(job.seconds);
    $("rBtns").innerHTML=`<a class="btn" href="${url}" download>⬇ MP3</a>`+
      (job.srt?`<a class="btn" href="/file/${encodeURIComponent(job.srt)}" download>⬇ Captions (SRT)</a>`:"");
    $("result").classList.add("on");
    loadLib();
  }catch(e){ $("err").textContent="⚠️ "+e.message+" — check your internet and try again."; }
  $("status").classList.remove("on"); $("go").disabled=false; $("preview").disabled=false;
}
$("go").onclick=()=>{const t=$("text").value.trim(); if(!t){$("text").focus();return;} generate(t,false);};
$("preview").onclick=()=>$("voice").value.startsWith("ur-") ? generate("آج ہم تاریخ کے ایک ایسے واقعے کی کہانی جانیں گے جس نے دنیا کا نقشہ ہمیشہ کے لیے بدل دیا۔",true) : generate("In 1518, the people of Strasbourg started dancing. And they could not stop. Nobody knew why.",true);
document.addEventListener("keydown",e=>{if((e.metaKey||e.ctrlKey)&&e.key==="Enter"){e.preventDefault();$("go").click();}});
$("folder").onclick=()=>fetch("/open-folder",{method:"POST"});

let libAudio=new Audio(), libPlaying=null;
async function loadLib(){
  const items=await (await fetch("/list")).json();
  if(!items.length){$("lib").innerHTML='<div class="empty">Nothing yet — your voiceovers will appear here.</div>';return;}
  $("lib").innerHTML=items.map(it=>{
    const name=it.mp3.replace(/^\d{8}_\d{6}_/,"").replace(/\.mp3$/,"").replace(/_/g," ");
    const d=new Date(it.mtime*1000);
    return `<div class="item"><button class="play" data-f="${encodeURIComponent(it.mp3)}">▶</button>
      <div style="min-width:0"><div class="n">${name}</div><div class="m">${fmt(it.seconds)} · ${d.toLocaleDateString()} ${d.toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"})}</div></div>
      <div class="a"><a class="btn mini" href="/file/${encodeURIComponent(it.mp3)}" download>MP3</a>${it.srt?`<a class="btn mini" href="/file/${encodeURIComponent(it.srt)}" download>SRT</a>`:""}<button class="btn mini del" title="Delete" data-f="${encodeURIComponent(it.mp3)}" data-n="${name}">🗑</button></div></div>`;}).join("");
  document.querySelectorAll(".del").forEach(b=>b.onclick=async()=>{
    if(!confirm(`Delete "${b.dataset.n}"?\n\nThe MP3 and its captions will be permanently removed.`)) return;
    const f=decodeURIComponent(b.dataset.f);
    if(libPlaying && libPlaying.endsWith(b.dataset.f)){libAudio.pause();}
    const r=await fetch("/delete",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({mp3:f})});
    if(!r.ok){alert("Could not delete this file.");return;}
    b.closest(".item").style.opacity="0"; setTimeout(loadLib,200);
  });
  document.querySelectorAll(".play").forEach(b=>b.onclick=()=>{
    const src="/file/"+b.dataset.f;
    document.querySelectorAll(".play").forEach(x=>x.textContent="▶");
    if(libPlaying===src && !libAudio.paused){libAudio.pause();return;}
    libAudio.src=src; libAudio.play(); libPlaying=src; b.textContent="❚❚";
    libAudio.onended=()=>b.textContent="▶";
  });
}

$("text").value=store.get("draft")||"";
renderPresets();
if(preset) applyPreset(); else { const v=store.get("voice"); if(v) $("voice").value=v; }
sync(); loadLib(); pollK();
</script></body></html>"""


def render_page():
    studio = "".join(f'<option value="{v}">🏛️ {n} — {d}</option>' for v, n, d in STUDIO_VOICES)
    hd = "".join(f'<option value="{v}">⭐ {n} — {d}</option>' for v, n, d, h in VOICES if h)
    std = "".join(f'<option value="{v}">{n} — {d}</option>' for v, n, d, h in VOICES if not h)
    urdu = "".join(f'<option value="{v}">🇵🇰 {n} — {d}</option>' for v, n, d in URDU_VOICES)
    opts = f'<optgroup label="Urdu (Pakistan)">{urdu}</optgroup>' + f'<optgroup label="Studio voices — license-free, offline (Apache 2.0)">{studio}</optgroup><optgroup label="HD voices (most human-like)">{hd}</optgroup><optgroup label="Standard voices">{std}</optgroup>'
    return PAGE.replace("__OPTIONS__", opts).replace("__PRESETS__", json.dumps(PRESETS))


# ---------------- server ----------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/":
            return self._send(200, render_page(), "text/html; charset=utf-8")
        if u.path == "/list":
            return self._send(200, json.dumps(list_outputs()))
        if u.path == "/kokoro-status":
            if KOKORO["state"] == "checking":
                KOKORO["state"] = "ready" if _kokoro_files_ready() else "missing"
            return self._send(200, json.dumps(KOKORO))
        if u.path == "/status":
            job = JOBS.get(parse_qs(u.query).get("id", [""])[0])
            return self._send(200 if job else 404, json.dumps(job or {"error": "unknown job"}))
        if u.path.startswith("/file/"):
            from urllib.parse import unquote
            name = os.path.basename(unquote(u.path[6:]))
            fp = os.path.join(OUT_DIR, name)
            if not os.path.isfile(fp):
                return self._send(404, '{"error":"not found"}')
            ctype = "audio/mpeg" if name.endswith(".mp3") else "text/plain; charset=utf-8"
            with open(fp, "rb") as f:
                return self._send(200, f.read(), ctype)
        self._send(404, '{"error":"not found"}')

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/open-folder":
            try:
                if sys.platform == "darwin":
                    subprocess.Popen(["open", OUT_DIR])
                elif os.name == "nt":
                    os.startfile(OUT_DIR)
                else:
                    subprocess.Popen(["xdg-open", OUT_DIR])
            except Exception:
                pass
            return self._send(200, "{}")
        if u.path == "/kokoro-download":
            kokoro_download()
            return self._send(200, json.dumps(KOKORO))
        if u.path == "/delete":
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                name = os.path.basename(body.get("mp3") or "")
                if not name.endswith(".mp3"):
                    return self._send(400, '{"error":"Bad file"}')
                for f in (name, name[:-4] + ".srt"):
                    fp = os.path.join(OUT_DIR, f)
                    if os.path.isfile(fp):
                        os.remove(fp)
                return self._send(200, "{}")
            except Exception as e:
                return self._send(500, json.dumps({"error": str(e)}))
        if u.path != "/generate":
            return self._send(404, '{"error":"not found"}')
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        except Exception:
            return self._send(400, '{"error":"Bad request"}')
        text = (body.get("text") or "").strip()
        if not text:
            return self._send(400, '{"error":"Script is empty"}')
        if body.get("voice") not in VOICE_IDS:
            return self._send(400, '{"error":"Unknown voice"}')
        for k, pat, d in (("rate", r"[+-]\d+%", "+0%"), ("pitch", r"[+-]\d+Hz", "+0Hz"), ("volume", r"[+-]\d+%", "+0%")):
            body[k] = body.get(k) or d
            if not re.fullmatch(pat, body[k]):
                return self._send(400, '{"error":"Bad setting"}')
        body["text"], body["story"] = text, bool(body.get("story"))
        job_id = uuid.uuid4().hex[:12]
        with JOBS_LOCK:
            JOBS[job_id] = {"status": "running", "done": 0, "total": 0, "started": time.time()}
        threading.Thread(target=job_thread, args=(job_id, body), daemon=True).start()
        self._send(200, json.dumps({"id": job_id}))


def main():
    if not os.path.exists(URDU_DICT_FILE):
        try:
            with open(URDU_DICT_FILE, "w", encoding="utf-8") as f:
                f.write(_URDU_DICT_TEMPLATE)
        except Exception:
            pass
    url = f"http://localhost:{PORT}"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"Already running — opening {url}")
        webbrowser.open(url)
        return
    print(f"\n  Voiceover Studio running at {url}")
    print(f"  Files are saved in: {OUT_DIR}")
    print("  Keep this window open. Close it (or press Ctrl+C) to stop.\n")
    if _KOKORO_OK:
        if _kokoro_files_ready():
            KOKORO.update(state="ready", pct=100)
        else:
            print("  Installing Studio voices in the background (one-time ~350 MB download)...")
            KOKORO["state"] = "missing"
            kokoro_download()
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
