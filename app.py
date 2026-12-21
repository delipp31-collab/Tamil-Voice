import io
import re
import wave
import lameenc
import streamlit as st
from google import genai
from google.genai import types

MODEL = "gemini-3.1-flash-tts-preview"
MAX_CHARS = 1500
RATE = 24000

VOICE_CATALOG = {
    "Vindemiatrix (Gentle · Warm match)": {
        "id": "Vindemiatrix",
        "tag": "Gentle",
        "desc": "Soft, serene middle register with peaceful phrasing.",
    },
    "Sulafat (Warm · Warm match)": {
        "id": "Sulafat",
        "tag": "Warm",
        "desc": "Tender, calm female voice ideal for heartfelt Tamil narration and prayer.",
    },
    "Aoede (Natural)": {
        "id": "Aoede",
        "tag": "Natural",
        "desc": "Relaxed, conversational human cadence for everyday Tamil & English.",
    },
    "Leda (Youthful)": {
        "id": "Leda",
        "tag": "Youthful",
        "desc": "Light, youthful higher-register female voice.",
    },
    "Kore (Clear)": {
        "id": "Kore",
        "tag": "Clear",
        "desc": "Crisp, steady female voice for announcements and readings.",
    },
}

STYLES = {
    "Devotional": (
        "Speak in a calm, warm, heartfelt, gentle female devotional tone with soft emotion, "
        "authentic natural Tamil pronunciation, smooth breathy phrasing, and peaceful pauses "
        "between sentences, never robotic or rushed."
    ),
    "Warm story": (
        "Speak softly and warmly like a caring human storyteller with natural expressive "
        "intonation, gentle warmth, and clear Tamil diction."
    ),
    "Everyday": (
        "Speak naturally, brightly, and effortlessly like a friendly real woman talking in person."
    ),
    "Calm": (
        "Speak very gently, soothingly, and peacefully in a soft late-evening comforting "
        "register with deliberate pauses."
    ),
    "Clear read": (
        "Speak clearly, warmly, and articulately like a polished radio host with balanced pacing."
    ),
}

QUICK_SAMPLES = {
    "Welcome": (
        "வணக்கம்! நீங்கள் தட்டச்சு செய்யும் தமிழ் உரையைத் தெளிவாகவும் இயல்பாகவும் கேட்கலாம். "
        "உங்கள் சாதனத்தில் தமிழ் குரல் தொகுப்பைத் தேர்ந்தெடுக்கவும்."
    ),
    "Devotional": (
        "அன்பான மனதுடன் அமைதியாக சுவாசியுங்கள். இன்று உங்கள் வாழ்வில் அமைதியும் சந்தோஷமும் "
        "நிறைந்திருக்கட்டும்."
    ),
    "Story": (
        "அந்தக் காலைப் பொழுதில் ஊரே அமைதியாக இருந்தது. மெதுவாகக் காற்று வீசியது, புதிய நம்பிக்கை "
        "எல்லோரது மனதிலும் மலர்ந்தது."
    ),
}

PROFILES = {
    "Natural": (1.00, 1.00),
    "Narrator": (0.92, 0.95),
    "Broadcast": (1.08, 1.02),
    "Relaxed": (0.85, 0.96),
}


def split_text(text, limit=MAX_CHARS):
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


def format_api_error(err):
    """Return a clean, user-friendly message for quota/rate-limit errors."""
    msg = str(err)
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
        retry_match = re.search(r"retry in ([^\.\n]+)", msg, re.IGNORECASE)
        retry_txt = f" Please try again in **{retry_match.group(1)}**." if retry_match else ""
        return (
            "Daily free quota reached (10 voice requests/day on the Gemini Free Tier)."
            f"{retry_txt} You can still play or download your previous audio below, "
            "or switch to a different Gemini API key in Streamlit Secrets."
        )
    return f"Audio generation failed: {err}"


def speak(client, text, voice_id, style_desc, speed=1.0, pitch=1.0):
    tuning = (
        f" Speaking pace: {speed:.2f}x relative to normal. "
        f"Tonal pitch register: {pitch:.2f}x relative to neutral."
    )
    prompt = f"### STYLE\n{style_desc}{tuning}\n\n#### TRANSCRIPT\n{text}"
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_id)
                )
            ),
        ),
    )
    candidates = response.candidates or []
    content = candidates[0].content if candidates else None
    audio = b"".join(
        p.inline_data.data
        for p in (content.parts if content and content.parts else [])
        if p.inline_data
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


def to_wav(pcm):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm)
    return buf.getvalue()


def generate_audio(script_text, api_key, voice_id, style_name, speed, pitch):
    chunks = split_text(script_text)
    if not chunks:
        return False
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version="v1beta"),
    )
    parts = []
    bar = st.progress(0.0, "Generating voice...")
    try:
        for i, chunk in enumerate(chunks):
            bar.progress(i / len(chunks), f"Part {i + 1} of {len(chunks)}...")
            parts.append(
                speak(client, chunk, voice_id, STYLES[style_name], speed, pitch)
            )
    finally:
        bar.empty()
    pcm = b"".join(parts)
    st.session_state.mp3 = to_mp3(pcm)
    st.session_state.wav = to_wav(pcm)
    return True


st.set_page_config(
    page_title="Jeni Voice • Voice Studio",
    page_icon="🎙️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

if "voice_label" not in st.session_state:
    st.session_state.voice_label = list(VOICE_CATALOG.keys())[0]
if "style" not in st.session_state:
    st.session_state.style = "Devotional"
if "speed" not in st.session_state:
    st.session_state.speed = 1.00
if "pitch" not in st.session_state:
    st.session_state.pitch = 1.00
if "script" not in st.session_state:
    st.session_state.script = QUICK_SAMPLES["Welcome"]

st.markdown(
    """
    <style>
    #MainMenu, footer, header {visibility: hidden;}
    .stApp {
        background-color: #FAF6F0;
        color: #241F1B;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }
    .block-container {
        max-width: 1080px !important;
        padding: 1.2rem 1.2rem 3rem 1.2rem !important;
        background-color: #FAF6F0;
    }
    @media (max-width: 640px) {
        .block-container {
            padding: 0.75rem 0.75rem 2rem 0.75rem !important;
        }
        .jv-title {
            font-size: 1.45rem !important;
        }
    }
    .jv-topbar {
        background: #FFFFFF;
        border: 1px solid #E2D9CE;
        border-radius: 20px;
        padding: 16px 22px;
        margin-bottom: 18px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 10px;
    }
    .jv-title {
        font-size: 1.75rem;
        font-weight: 800;
        color: #241F1B;
        margin: 0;
        line-height: 1.15;
        letter-spacing: -0.02em;
    }
    .jv-sub {
        font-size: 0.84rem;
        color: #6B625A;
        margin: 2px 0 0 0;
    }
    .jv-ready {
        background-color: #E3EFEF;
        color: #2D5A5E;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        padding: 6px 14px;
        border-radius: 999px;
        display: inline-flex;
        align-items: center;
        gap: 6px;
    }
    .jv-dot {
        width: 8px;
        height: 8px;
        background-color: #2D5A5E;
        border-radius: 50%;
        display: inline-block;
    }
    .jv-label {
        font-size: 0.78rem;
        font-weight: 700;
        color: #6B625A;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        margin: 6px 0 6px 2px;
    }
    .stTextArea textarea {
        background-color: #FFFFFF !important;
        border: 1px solid #D7CCC0 !important;
        border-radius: 18px !important;
        padding: 16px !important;
        color: #241F1B !important;
        font-size: 1.02rem !important;
        line-height: 1.6 !important;
    }
    .stTextArea textarea:focus {
        border-color: #D84A27 !important;
        box-shadow: 0 0 0 1px #D84A27 !important;
    }
    .stSelectbox > div > div {
        background-color: #FFFFFF !important;
        border: 1px solid #D7CCC0 !important;
        border-radius: 14px !important;
        color: #241F1B !important;
    }
    .jv-kpi-row {
        display: flex;
        gap: 10px;
        margin: 10px 0 14px 0;
        flex-wrap: wrap;
    }
    .jv-kpi {
        flex: 1;
        min-width: 85px;
        background: #FFFFFF;
        border: 1px solid #E2D9CE;
        border-radius: 14px;
        padding: 10px 12px;
        text-align: center;
    }
    .jv-kpi-val {
        font-size: 1.05rem;
        font-weight: 800;
        color: #241F1B;
    }
    .jv-kpi-lbl {
        font-size: 0.68rem;
        color: #6B625A;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-top: 2px;
    }
    div.stButton > button {
        border-radius: 999px !important;
        border: 1px solid #CFC4B8 !important;
        background-color: #FFFFFF !important;
        color: #241F1B !important;
        font-weight: 600 !important;
        font-size: 0.86rem !important;
        padding: 0.45rem 0.85rem !important;
        transition: all 0.15s ease !important;
    }
    div.stButton > button:hover {
        border-color: #D84A27 !important;
        color: #D84A27 !important;
    }
    div.stButton > button[kind="primary"] {
        background-color: #D84A27 !important;
        border: 1px solid #D84A27 !important;
        color: #FFFFFF !important;
        font-weight: 700 !important;
        font-size: 1rem !important;
        padding: 0.72rem 1.2rem !important;
        border-radius: 14px !important;
    }
    div.stButton > button[kind="primary"]:hover {
        background-color: #C23F1F !important;
        color: #FFFFFF !important;
    }
    div.stDownloadButton > button {
        border-radius: 14px !important;
        border: 1.5px solid #2D5A5E !important;
        background-color: #FFFFFF !important;
        color: #2D5A5E !important;
        font-weight: 700 !important;
        font-size: 0.9rem !important;
        padding: 0.62rem 1rem !important;
        width: 100%;
    }
    div.stDownloadButton > button:hover {
        background-color: #2D5A5E !important;
        color: #FFFFFF !important;
    }
    .jv-voice-note {
        background: #FCEAE4;
        border: 1px solid #F0C4B4;
        border-radius: 12px;
        padding: 10px 12px;
        font-size: 0.82rem;
        color: #5C2B1B;
        margin: 8px 0 12px 0;
    }
    .jv-panel {
        background: #FFFFFF;
        border: 1px solid #E2D9CE;
        border-radius: 20px;
        padding: 18px;
        margin-bottom: 14px;
    }
    .jv-player-box {
        background: #FFFFFF;
        border: 1.5px solid #2D5A5E;
        border-radius: 20px;
        padding: 18px;
        margin-top: 14px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

api_key = st.secrets.get("GEMINI_API_KEY")
if not api_key:
    st.error("Missing GEMINI_API_KEY in Streamlit Secrets.")
    st.stop()

st.markdown(
    """
    <div class="jv-topbar">
        <div>
            <p class="jv-title">🎙️ Jeni Voice Studio</p>
            <p class="jv-sub">Tamil Text-to-Speech • All-in-One Dashboard</p>
        </div>
        <div class="jv-ready"><span class="jv-dot"></span> READY</div>
    </div>
    """,
    unsafe_allow_html=True,
)

left_col, right_col = st.columns([1.45, 1], gap="large")

with left_col:
    st.markdown('<div class="jv-label">Tamil Script</div>', unsafe_allow_html=True)
    st.text_area(
        "Tamil Script",
        key="script",
        height=230,
        placeholder="உங்கள் தமிழ் உரையை இங்கே தட்டச்சு செய்யவும் அல்லது ஒட்டவும்...",
        label_visibility="collapsed",
    )

    script_val = st.session_state.script.strip()
    words = len(script_val.split()) if script_val else 0
    chars = len(script_val)
    parts_count = len(split_text(script_val)) if script_val else 0
    est_sec = max(1, round(chars / 35 / max(st.session_state.speed, 0.5))) if chars else 0

    st.markdown(
        f"""
        <div class="jv-kpi-row">
            <div class="jv-kpi">
                <div class="jv-kpi-val">{words}</div>
                <div class="jv-kpi-lbl">Words</div>
            </div>
            <div class="jv-kpi">
                <div class="jv-kpi-val">{chars}</div>
                <div class="jv-kpi-lbl">Chars</div>
            </div>
            <div class="jv-kpi">
                <div class="jv-kpi-val">~{est_sec}s</div>
                <div class="jv-kpi-lbl">Est. Length</div>
            </div>
            <div class="jv-kpi">
                <div class="jv-kpi-val">{parts_count}</div>
                <div class="jv-kpi-lbl">Parts</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="jv-label">Quick Samples</div>', unsafe_allow_html=True)
    q1, q2, q3, q4 = st.columns(4)
    with q1:
        if st.button("Welcome", use_container_width=True):
            st.session_state.script = QUICK_SAMPLES["Welcome"]
            st.rerun()
    with q2:
        if st.button("Devotional", use_container_width=True):
            st.session_state.script = QUICK_SAMPLES["Devotional"]
            st.rerun()
    with q3:
        if st.button("Story", use_container_width=True):
            st.session_state.script = QUICK_SAMPLES["Story"]
            st.rerun()
    with q4:
        if st.button("↺ Clear", use_container_width=True):
            st.session_state.script = ""
            st.session_state.pop("mp3", None)
            st.session_state.pop("wav", None)
            st.rerun()

with right_col:
    st.markdown('<div class="jv-panel">', unsafe_allow_html=True)

    st.markdown('<div class="jv-label" style="margin-top:0;">Voice</div>', unsafe_allow_html=True)
    st.session_state.voice_label = st.selectbox(
        "Voice",
        list(VOICE_CATALOG.keys()),
        index=list(VOICE_CATALOG.keys()).index(st.session_state.voice_label),
        label_visibility="collapsed",
    )
    active_voice = VOICE_CATALOG[st.session_state.voice_label]
    st.markdown(
        f'<div class="jv-voice-note"><b>{active_voice["tag"]}:</b> {active_voice["desc"]}</div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="jv-label">Delivery Style</div>', unsafe_allow_html=True)
    st.session_state.style = st.selectbox(
        "Delivery Style",
        list(STYLES.keys()),
        index=list(STYLES.keys()).index(st.session_state.style),
        label_visibility="collapsed",
    )

    st.markdown('<div class="jv-label" style="margin-top:14px;">Tuning Profiles</div>', unsafe_allow_html=True)
    p1, p2, p3, p4 = st.columns(4)
    for col, (pname, (pspeed, ppitch)) in zip((p1, p2, p3, p4), PROFILES.items()):
        with col:
            if st.button(pname, key=f"prof_{pname}", use_container_width=True):
                st.session_state.speed = pspeed
                st.session_state.pitch = ppitch
                st.rerun()

    st.session_state.speed = st.slider(
        f"Speed ({st.session_state.speed:.2f}x)",
        0.70,
        1.50,
        float(st.session_state.speed),
        0.05,
    )
    st.session_state.pitch = st.slider(
        f"Pitch ({st.session_state.pitch:.2f})",
        0.70,
        1.50,
        float(st.session_state.pitch),
        0.05,
    )

    st.write("")
    if st.button("▶  Generate Audio", type="primary", use_container_width=True, disabled=not script_val):
        try:
            if generate_audio(
                script_val,
                api_key,
                active_voice["id"],
                st.session_state.style,
                st.session_state.speed,
                st.session_state.pitch,
            ):
                st.toast("Audio ready!", icon="✅")
        except Exception as err:
            st.warning(format_api_error(err))

    st.markdown("</div>", unsafe_allow_html=True)

if "mp3" in st.session_state:
    st.markdown('<div class="jv-player-box">', unsafe_allow_html=True)
    st.markdown('<div class="jv-label" style="margin-top:0;color:#2D5A5E;">Ready to Play & Download</div>', unsafe_allow_html=True)
    st.audio(st.session_state.mp3, format="audio/mpeg")
    d1, d2 = st.columns(2)
    with d1:
        st.download_button(
            "⬇️ Download MP3 (128kbps)",
            st.session_state.mp3,
            "jeni_voice.mp3",
            "audio/mpeg",
            use_container_width=True,
        )
    with d2:
        st.download_button(
            "⬇️ Download WAV (Studio)",
            st.session_state.wav,
            "jeni_voice.wav",
            "audio/wav",
            use_container_width=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)
