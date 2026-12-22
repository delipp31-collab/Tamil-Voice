import datetime
import re

import lameenc
import streamlit as st
from google import genai
from google.genai import types

MODEL = "gemini-3.1-flash-tts-preview"
MAX_CHARS = 1500
RATE = 24000

VOICES = {
    "Sulafat": ("Warm", "Tender, calm female voice ideal for heartfelt Tamil narration and prayer."),
    "Vindemiatrix": ("Gentle", "Soft, serene middle register with peaceful phrasing."),
    "Aoede": ("Natural", "Relaxed, conversational human cadence for everyday Tamil & English."),
    "Leda": ("Youthful", "Light, youthful higher-register female voice."),
    "Kore": ("Clear", "Crisp, steady female voice for announcements and readings."),
}
STYLES = {
    "Devotional": "Speak in a calm, warm, heartfelt, gentle female devotional tone with soft emotion, "
    "authentic natural Tamil pronunciation, smooth breathy phrasing, and peaceful pauses between "
    "sentences, never robotic or rushed.",
    "Warm story": "Speak softly and warmly like a caring human storyteller with natural expressive "
    "intonation, gentle warmth, and clear Tamil diction.",
    "Everyday": "Speak naturally, brightly, and effortlessly like a friendly real woman talking in person.",
    "Calm night": "Speak very gently, soothingly, and peacefully in a soft late-evening comforting "
    "register with deliberate pauses.",
    "Clear read": "Speak clearly, warmly, and articulately like a polished radio host with balanced pacing.",
}
SPEEDS = {
    "Relaxed": 0.75,
    "Devotional": 0.80,
    "Narrator": 0.88,
    "Natural": 1.00,
    "Broadcast": 1.12,
    "Brisk": 1.45,
}
SAMPLES = {
    "வணக்கம்": "வணக்கம்! நீங்கள் தட்டச்சு செய்யும் தமிழ் உரையைத் தெளிவாகவும் இயல்பாகவும் கேட்கலாம்.",
    "Calm note": "Take a slow breath. Let your shoulders drop, and read one clear sentence at a time.",
    "Broadcast": "Welcome to Jeni Voice. Everything you type here is spoken in a natural studio voice.",
}
DAILY_LIMIT = 60  # voice requests per day for the whole app

CSS = """
<style>
:root { --bg:#F7F4EE; --card:#FFFDF9; --ink:#1D1B18; --muted:#5A544B; --line:#D7D0C3;
        --vermilion:#D94A2B; --vermilion-bg:#FFDAD1; --teal:#1F5B63; --teal-bg:#C6EAEF; --chip:#F2EEE6; }
.stApp, [data-testid="stHeader"] { background: var(--bg) !important; }
.stApp, .stApp p, .stApp label, .stApp span, .stApp li, .stApp h1, .stApp h2, .stApp h3,
.stApp div[data-testid="stMarkdownContainer"] { color: var(--ink); }
.block-container { max-width: 640px; padding-top: 1.4rem; padding-bottom: 3rem; }
h1 { font-size: 1.7rem !important; letter-spacing: -0.02em; }
.sub { color: var(--muted) !important; font-size: .9rem; margin: -.4rem 0 .8rem; }
.lbl { color: var(--muted) !important; font-size: .78rem; letter-spacing: .08em; text-transform: uppercase; margin: 1rem 0 .3rem; }
/* tabs = bottom-nav style */
.stTabs [data-baseweb="tab-list"] { gap: 6px; background: var(--chip); padding: 5px; border-radius: 999px; border: 0; }
.stTabs [data-baseweb="tab"] { flex: 1; justify-content: center; border-radius: 999px; height: 40px; }
.stTabs [aria-selected="true"] { background: var(--vermilion-bg) !important; }
.stTabs [aria-selected="true"] p { color: var(--vermilion) !important; font-weight: 600; }
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"], .stTabs [role="tablist"]::after { display: none !important; }
/* text area card */
.stTextArea textarea { background: var(--card) !important; color: var(--ink) !important; font-size: 1.15rem;
    line-height: 1.7; border: 1px solid var(--line) !important; border-radius: 22px !important; padding: 18px !important; }
.stTextArea [data-baseweb="textarea"], .stTextArea [data-baseweb="base-input"] { background: var(--card) !important; border-radius: 22px !important; }
.stats { display:flex; justify-content:space-between; font-family: ui-monospace, Menlo, monospace;
    font-size: .8rem; color: var(--muted) !important; padding: 2px 8px 0; }
.stats b { color: var(--teal) !important; font-weight: 500; }
/* summary chips */
.chips { display:grid; grid-template-columns:1fr 1fr; gap:10px; margin: 14px 0 4px; }
.chip { background: var(--chip); border: 1px solid var(--line); border-radius: 20px; padding: 12px 16px; }
.chip small { display:block; font-family: ui-monospace, Menlo, monospace; font-size:.72rem; letter-spacing:.1em;
    text-transform:uppercase; color: var(--muted) !important; }
.chip span { font-size: 1.05rem; font-weight: 500; }
/* pills */
[data-testid="stPills"] button, [data-testid="stBaseButton-pills"], [data-testid="stBaseButton-pillsActive"] {
    border-radius: 999px !important; border: 1px solid var(--line) !important; background: transparent !important; color: var(--ink) !important; }
[data-testid="stBaseButton-pillsActive"] { background: var(--teal-bg) !important; border-color: var(--teal-bg) !important; color: #002024 !important; }
/* buttons */
.stButton > button, .stDownloadButton > button { border-radius: 999px; min-height: 3rem; font-weight: 600;
    border: 1px solid var(--line); background: var(--card); color: var(--ink); }
.stButton > button[kind="primary"] { background: var(--vermilion); color: #fff; border: none; }
.stButton > button[kind="primary"]:hover { background: #b83c20; color:#fff; }
.stDownloadButton > button { background: var(--teal); color: #fff; border: none; }
.vcard { background: var(--card); border: 1px solid var(--line); border-radius: 22px; padding: 14px 18px 10px; margin-top: 12px; }
.vcard.on { border-color: var(--vermilion); box-shadow: 0 0 0 1px var(--vermilion) inset; }
.vcard h4 { margin: 0; font-size: 1.1rem; } .vcard h4 em { font-style: normal; font-size:.75rem; color: var(--teal) !important;
    background: var(--teal-bg); border-radius: 999px; padding: 2px 10px; margin-left: 8px; }
.vcard p { margin: 4px 0 8px; color: var(--muted) !important; font-size: .9rem; }
[data-testid="stSlider"] [role="slider"] { background: var(--vermilion) !important; }
footer, #MainMenu { visibility: hidden; }
</style>
"""


def split_text(text, limit=MAX_CHARS):
    """Cut at a line or sentence end if possible, else at a space."""
    chunks, rest = [], text.strip()
    while len(rest) > limit:
        window = rest[:limit]
        cut = max(window.rfind(c) for c in ".!?\n") + 1
        if cut < limit // 2:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = limit
        chunks.append(rest[:cut].strip())
        rest = rest[cut:].strip()
    if rest:
        chunks.append(rest)
    return chunks


def pace_hint(rate):
    if rate < 0.85:
        return "Speak at a slow, unhurried pace."
    if rate > 1.25:
        return "Speak at a brisk, lively pace."
    return "Speak at a natural, relaxed pace."


def speak(client, text, voice, style, rate):
    """Return raw 16-bit mono PCM for one part."""
    prompt = (
        f"{style} {pace_hint(rate)}\n\n"
        f"Read the following text aloud exactly as written, with no extra commentary:\n{text}"
    )
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
                )
            ),
        ),
    )
    candidates = response.candidates or []
    content = candidates[0].content if candidates else None
    audio = b"".join(
        p.inline_data.data for p in (content.parts if content and content.parts else []) if p.inline_data
    )
    if not audio:
        raise RuntimeError("No audio came back. Please try again.")
    return audio


def to_mp3(pcm):
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(128)
    encoder.set_in_sample_rate(RATE)
    encoder.set_channels(1)
    encoder.set_quality(2)
    return bytes(encoder.encode(pcm) + encoder.flush())


@st.cache_resource
def usage():
    return {"day": None, "count": 0}


def use_quota(n):
    """Shared daily cap so a public link can't drain the free quota. Returns False if over."""
    u = usage()
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-8))).date()  # US Pacific reset
    if u["day"] != today:
        u["day"], u["count"] = today, 0
    if u["count"] + n > DAILY_LIMIT:
        return False
    u["count"] += n
    return True


def set_sample():
    key = st.session_state.get("sample")
    if key:
        st.session_state["text"] = SAMPLES[key]


st.set_page_config(page_title="Jeni Voice", page_icon="🎙️", layout="centered")
st.markdown(CSS, unsafe_allow_html=True)

ss = st.session_state
ss.setdefault("text", "")
ss.setdefault("voice", "Sulafat")
ss.setdefault("style", "Devotional")
ss.setdefault("speed_name", "Devotional")
ss.setdefault("rate", SPEEDS["Devotional"])

st.title("Jeni Voice")
st.markdown('<p class="sub">Natural Tamil studio voices. Type, listen, download.</p>', unsafe_allow_html=True)

tab_speak, tab_voices, tab_tune = st.tabs(["🎙 Speak", "🗣 Voices", "🎚 Tune"])

with tab_speak:
    st.text_area("Your text", key="text", height=260, label_visibility="collapsed",
                 placeholder="உங்கள் தமிழ் வாசகங்களை இங்கே உள்ளிடவும்...")
    text = ss["text"].strip()
    chunks = split_text(text)
    words = len(text.split())
    secs = round(len(text) / 18)  # about 18 characters of Tamil per second at normal pace
    secs = round(secs / ss["rate"])
    st.markdown(
        f'<div class="stats"><span>{words} words · {len(text)} chars</span>'
        f'<b>~{secs // 60}m {secs % 60}s</b></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="chips"><div class="chip"><small>Voice</small><span>{ss["voice"]} · {VOICES[ss["voice"]][0]}</span></div>'
        f'<div class="chip"><small>Speed</small><span>{ss["speed_name"]}</span></div></div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="lbl">Delivery style</div>', unsafe_allow_html=True)
    st.pills("Delivery style", list(STYLES), key="style", label_visibility="collapsed")
    st.markdown('<div class="lbl">Quick samples</div>', unsafe_allow_html=True)
    st.pills("Quick samples", list(SAMPLES), key="sample", on_change=set_sample, label_visibility="collapsed")

    st.write("")
    if chunks:
        st.caption(f"{len(chunks)} voice request(s)" + (" · long text is split and joined automatically" if len(chunks) > 1 else ""))
    if st.button("Generate MP3", type="primary", use_container_width=True, disabled=not chunks):
        ss.pop("audio", None)
        if not use_quota(len(chunks)):
            st.error("Today's free limit for this app is used up. Please try again tomorrow.")
        else:
            bar = st.progress(0.0, "Generating...")
            try:
                client = genai.Client(
                    api_key=st.secrets["GEMINI_API_KEY"],
                    http_options=types.HttpOptions(api_version="v1beta"),
                )
                parts = []
                for i, chunk in enumerate(chunks):
                    bar.progress(i / len(chunks), f"Part {i + 1} of {len(chunks)}...")
                    parts.append(speak(client, chunk, ss["voice"], STYLES[ss["style"]], ss["rate"]))
                ss["audio"] = to_mp3(b"".join(parts))
            except Exception as err:
                st.error(f"Audio generation failed: {err}")
            bar.empty()

    if "audio" in ss:
        st.audio(ss["audio"], format="audio/mpeg")
        st.download_button("Download MP3", ss["audio"], "jeni_voice.mp3", "audio/mpeg", use_container_width=True)

with tab_voices:
    st.markdown('<div class="lbl">Studio neural voices</div>', unsafe_allow_html=True)
    for name, (tone, desc) in VOICES.items():
        on = ss["voice"] == name
        st.markdown(
            f'<div class="vcard {"on" if on else ""}"><h4>{name}<em>{tone}</em></h4><p>{desc}</p></div>',
            unsafe_allow_html=True,
        )
        if st.button("✓ Active" if on else "Use this voice", key=f"v_{name}", disabled=on, use_container_width=True):
            ss["voice"] = name
            st.rerun()

with tab_tune:
    st.markdown('<div class="lbl">Speed preset</div>', unsafe_allow_html=True)
    pick = st.pills("Speed preset", list(SPEEDS), default=ss["speed_name"], label_visibility="collapsed")
    if pick and pick != ss["speed_name"]:
        ss["speed_name"], ss["rate"] = pick, SPEEDS[pick]
        st.rerun()
    st.markdown('<div class="lbl">Fine speed</div>', unsafe_allow_html=True)
    new_rate = st.slider("Fine speed", 0.6, 1.5, float(ss["rate"]), 0.05, format="%.2fx", label_visibility="collapsed")
    if abs(new_rate - ss["rate"]) > 1e-9:
        ss["rate"] = new_rate
        ss["speed_name"] = "Custom"
    st.caption("Speed is a hint to the AI voice: slow (under 0.85x), natural, or brisk (over 1.25x). "
               "It does not stretch the audio.")
