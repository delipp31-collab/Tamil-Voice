import lameenc
import streamlit as st
from google import genai
from google.genai import types

MODEL = "gemini-3.1-flash-tts-preview"
MAX_CHARS = 1500
RATE = 24000

VOICES = {
    "Sulafat (warm)": "Sulafat",
    "Vindemiatrix (gentle)": "Vindemiatrix",
    "Aoede (natural)": "Aoede",
    "Leda (youthful)": "Leda",
    "Kore (clear)": "Kore",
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


def speak(client, text, voice, style):
    """Return raw 16-bit mono PCM for one part."""
    prompt = f"### STYLE\n{style}\n\n#### TRANSCRIPT\n{text}"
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


# --- Mobile APK App Config & Styling ---
st.set_page_config(
    page_title="Tamil Voice Studio",
    page_icon="🎙️",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    #MainMenu, footer, header {visibility: hidden;}
    .stApp {
        background: #e8eef5;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }
    .block-container {
        max-width: 460px !important;
        padding-top: 1.2rem !important;
        padding-bottom: 2.5rem !important;
    }
    .app-header {
        background: linear-gradient(145deg, #f3f7fc, #dce5f0);
        border-radius: 22px;
        padding: 18px 20px;
        margin-bottom: 18px;
        box-shadow: 7px 7px 14px #c5d0de, -7px -7px 14px #ffffff;
        display: flex;
        align-items: center;
        justify-content: space-between;
    }
    .app-title {
        font-size: 1.25rem;
        font-weight: 800;
        color: #1e293b;
        margin: 0;
        line-height: 1.2;
    }
    .app-subtitle {
        font-size: 0.78rem;
        color: #64748b;
        margin: 2px 0 0 0;
    }
    .app-badge {
        background: linear-gradient(135deg, #2563eb, #4f46e5);
        color: #ffffff;
        font-size: 0.7rem;
        font-weight: 700;
        padding: 5px 10px;
        border-radius: 999px;
        box-shadow: 2px 3px 8px rgba(37, 99, 235, 0.35);
    }
    .stats-row {
        display: flex;
        gap: 12px;
        margin-bottom: 16px;
    }
    .stat-card {
        flex: 1;
        background: #e8eef5;
        border-radius: 16px;
        padding: 12px 10px;
        text-align: center;
        box-shadow: 5px 5px 10px #c5d0de, -5px -5px 10px #ffffff;
    }
    .stat-val {
        font-size: 1.1rem;
        font-weight: 800;
        color: #1e293b;
    }
    .stat-lbl {
        font-size: 0.68rem;
        color: #64748b;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        margin-top: 2px;
    }
    .stTextArea textarea {
        background: #e8eef5 !important;
        border: none !important;
        border-radius: 18px !important;
        padding: 14px !important;
        color: #1e293b !important;
        font-size: 0.95rem !important;
        box-shadow: inset 4px 4px 8px #c5d0de, inset -4px -4px 8px #ffffff !important;
    }
    .stTextArea textarea:focus {
        box-shadow: inset 4px 4px 8px #c5d0de, inset -4px -4px 8px #ffffff, 0 0 0 2px #3b82f6 !important;
    }
    .stSelectbox > div > div {
        background: #e8eef5 !important;
        border: none !important;
        border-radius: 14px !important;
        color: #1e293b !important;
        box-shadow: 4px 4px 8px #c5d0de, -4px -4px 8px #ffffff !important;
    }
    div.stButton > button[kind="primary"] {
        width: 100%;
        border-radius: 16px !important;
        border: none !important;
        padding: 0.85rem 1rem !important;
        font-size: 1rem !important;
        font-weight: 700 !important;
        color: #ffffff !important;
        background: linear-gradient(145deg, #3b82f6, #2563eb) !important;
        box-shadow: 5px 5px 12px #b8c6d8, -3px -3px 8px #ffffff !important;
        transition: all 0.15s ease !important;
    }
    div.stButton > button[kind="primary"]:active {
        transform: scale(0.98);
        box-shadow: inset 3px 3px 6px #1d4ed8 !important;
    }
    div.stDownloadButton > button {
        width: 100%;
        border-radius: 14px !important;
        border: none !important;
        padding: 0.7rem 1rem !important;
        font-weight: 700 !important;
        color: #1e293b !important;
        background: #e8eef5 !important;
        box-shadow: 5px 5px 10px #c5d0de, -5px -5px 10px #ffffff !important;
    }
    .section-label {
        font-size: 0.78rem;
        font-weight: 700;
        color: #475569;
        text-transform: uppercase;
        letter-spacing: 0.6px;
        margin: 12px 0 6px 4px;
    }
    .player-card {
        background: #e8eef5;
        border-radius: 18px;
        padding: 14px;
        margin-top: 16px;
        box-shadow: 6px 6px 12px #c5d0de, -6px -6px 12px #ffffff;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Check API key secret
api_key = st.secrets.get("GEMINI_API_KEY")
if not api_key:
    st.error("Missing GEMINI_API_KEY in Streamlit Secrets.")
    st.stop()

# App Header
st.markdown(
    """
    <div class="app-header">
        <div>
            <p class="app-title">🎙️ Tamil Voice Studio</p>
            <p class="app-subtitle">AI Text-to-Speech • MP3</p>
        </div>
        <span class="app-badge">STUDIO</span>
    </div>
    """,
    unsafe_allow_html=True,
)

# Script Input
st.markdown('<div class="section-label">Tamil Script</div>', unsafe_allow_html=True)
text = st.text_area(
    "Tamil Script",
    height=180,
    placeholder="உங்கள் தமிழ் உரையை இங்கே தட்டச்சு செய்யவும் அல்லது ஒட்டவும்...",
    label_visibility="collapsed",
)

chunks = split_text(text)
char_count = len(text.strip())
part_count = len(chunks)

# Mini Dashboard Stats
st.markdown(
    f"""
    <div class="stats-row">
        <div class="stat-card">
            <div class="stat-val">{char_count}</div>
            <div class="stat-lbl">Characters</div>
        </div>
        <div class="stat-card">
            <div class="stat-val">{part_count}</div>
            <div class="stat-lbl">Parts</div>
        </div>
        <div class="stat-card">
            <div class="stat-val">128k</div>
            <div class="stat-lbl">MP3 Quality</div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Voice & Style Controls
col1, col2 = st.columns(2)
with col1:
    st.markdown('<div class="section-label">Voice</div>', unsafe_allow_html=True)
    voice = st.selectbox("Voice", list(VOICES), label_visibility="collapsed")
with col2:
    st.markdown('<div class="section-label">Style</div>', unsafe_allow_html=True)
    style = st.selectbox("Style", list(STYLES), label_visibility="collapsed")

st.write("")
if st.button("✨ Generate MP3", type="primary", disabled=not chunks):
    st.session_state.pop("audio", None)
    bar = st.progress(0.0, "Preparing voice...")
    try:
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(api_version="v1beta"),
        )
        parts = []
        for i, chunk in enumerate(chunks):
            bar.progress(i / len(chunks), f"Generating part {i + 1} of {len(chunks)}...")
            parts.append(speak(client, chunk, VOICES[voice], STYLES[style]))
        st.session_state["audio"] = to_mp3(b"".join(parts))
        bar.empty()
        st.toast("MP3 ready!", icon="✅")
    except Exception as err:
        bar.empty()
        st.error(f"Audio generation failed: {err}")

# Audio Player Card
if "audio" in st.session_state:
    st.markdown('<div class="player-card"><div class="section-label" style="margin-top:0;">Ready to Play</div>', unsafe_allow_html=True)
    st.audio(st.session_state["audio"], format="audio/mpeg")
    st.write("")
    st.download_button(
        "⬇️ Download MP3",
        st.session_state["audio"],
        "tamil_voice.mp3",
        "audio/mpeg",
    )
    st.markdown("</div>", unsafe_allow_html=True)
