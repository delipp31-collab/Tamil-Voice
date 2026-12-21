import asyncio
import io
import re
import wave
import edge_tts
import lameenc
import streamlit as st
from gtts import gTTS

try:
    from google import genai
    from google.genai import types
    HAS_GENAI = True
except Exception:
    HAS_GENAI = False

GEMINI_MODEL = "gemini-3.1-flash-tts-preview"
MAX_CHARS = 1500
RATE = 24000

EDGE_VOICES = {
    "Pallavi (Tamil Female · India)": {
        "voice": "ta-IN-PallaviNeural",
        "tag": "Female",
        "desc": "Clear, natural Indian Tamil female neural voice.",
    },
    "Valluvar (Tamil Male · India)": {
        "voice": "ta-IN-ValluvarNeural",
        "tag": "Male",
        "desc": "Steady, warm Indian Tamil male neural voice.",
    },
    "Surya (Tamil Male · Singapore)": {
        "voice": "ta-SG-SuryaNeural",
        "tag": "Male",
        "desc": "Smooth Singapore Tamil male neural voice.",
    },
    "Kani (Tamil Female · Singapore)": {
        "voice": "ta-SG-KaniNeural",
        "tag": "Female",
        "desc": "Bright Singapore Tamil female neural voice.",
    },
}

GEMINI_VOICES = {
    "Vindemiatrix (Gentle)": "Vindemiatrix",
    "Sulafat (Warm)": "Sulafat",
    "Aoede (Natural)": "Aoede",
    "Leda (Youthful)": "Leda",
    "Kore (Clear)": "Kore",
}

STYLES = {
    "Devotional": (
        "Speak in a calm, warm, heartfelt, gentle female devotional tone with soft emotion, "
        "authentic natural Tamil pronunciation, smooth breathy phrasing, and peaceful pauses."
    ),
    "Warm story": (
        "Speak softly and warmly like a caring human storyteller with natural expressive intonation."
    ),
    "Everyday": (
        "Speak naturally, brightly, and effortlessly like a friendly real woman talking in person."
    ),
    "Calm": (
        "Speak very gently, soothingly, and peacefully with deliberate pauses."
    ),
}

QUICK_SAMPLES = {
    "Welcome": (
        "வணக்கம்! நீங்கள் தட்டச்சு செய்யும் தமிழ் உரையைத் தெளிவாகவும் இயல்பாகவும் கேட்கலாம்."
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
    "Narrator": (0.90, 0.95),
    "Broadcast": (1.08, 1.02),
    "Relaxed": (0.82, 0.96),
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


def _rate_str(speed: float) -> str:
    pct = int(round((speed - 1.0) * 100))
    return f"{pct:+d}%"


def _pitch_str(pitch: float) -> str:
    hz = int(round((pitch - 1.0) * 40))
    return f"{hz:+d}Hz"


async def _edge_chunk_mp3(text: str, voice: str, speed: float, pitch: float) -> bytes:
    buf = io.BytesIO()
    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=_rate_str(speed),
        pitch=_pitch_str(pitch),
    )
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    data = buf.getvalue()
    if not data:
        raise RuntimeError("Edge TTS returned empty audio.")
    return data


def generate_edge_mp3(chunks, voice, speed, pitch, bar) -> bytes:
    parts = []
    for i, chunk in enumerate(chunks):
        bar.progress(i / len(chunks), f"Edge TTS · Part {i + 1} of {len(chunks)}...")
        parts.append(asyncio.run(_edge_chunk_mp3(chunk, voice, speed, pitch)))
    return b"".join(parts)


def generate_gtts_mp3(chunks, speed, bar) -> bytes:
    slow = speed < 0.9
    parts = []
    for i, chunk in enumerate(chunks):
        bar.progress(i / len(chunks), f"gTTS · Part {i + 1} of {len(chunks)}...")
        buf = io.BytesIO()
        gTTS(text=chunk, lang="ta", slow=slow).write_to_fp(buf)
        parts.append(buf.getvalue())
    return b"".join(parts)


def to_mp3(pcm: bytes) -> bytes:
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(128)
    encoder.set_in_sample_rate(RATE)
    encoder.set_channels(1)
    encoder.set_quality(2)
    return bytes(encoder.encode(pcm) + encoder.flush())


def pcm_to_wav(pcm: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm)
    return buf.getvalue()


def generate_gemini_mp3(chunks, voice_name, style_name, speed, pitch, bar):
    if not HAS_GENAI:
        raise RuntimeError("google-genai is not installed.")
    api_key = st.secrets.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Add GEMINI_API_KEY in Streamlit Secrets to use Gemini.")
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version="v1beta"),
    )
    style_desc = STYLES[style_name]
    parts = []
    for i, chunk in enumerate(chunks):
        bar.progress(i / len(chunks), f"Gemini · Part {i + 1} of {len(chunks)}...")
        prompt = (
            f"### STYLE\n{style_desc} Pace: {speed:.2f}x, Pitch: {pitch:.2f}x.\n\n"
            f"#### TRANSCRIPT\n{chunk}"
        )
        res = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                    )
                ),
            ),
        )
        candidates = res.candidates or []
        content = candidates[0].content if candidates else None
        audio = b"".join(
            p.inline_data.data
            for p in (content.parts if content and content.parts else [])
            if p.inline_data
        )
        if not audio:
            raise RuntimeError("Gemini returned no audio.")
        parts.append(audio)
    pcm = b"".join(parts)
    return to_mp3(pcm), pcm_to_wav(pcm)


def format_err(err: Exception) -> str:
    msg = str(err)
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg:
        m = re.search(r"retry in ([^\.\n]+)", msg, re.IGNORECASE)
        wait = f" (retry in {m.group(1)})" if m else ""
        return f"Gemini daily quota reached{wait}. Switch Engine to Edge Neural."
    return f"Generation failed: {msg}"


st.set_page_config(
    page_title="Jeni Voice Studio",
    page_icon="🎙️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

if "engine" not in st.session_state:
    st.session_state.engine = "Edge Neural (Free)"
if "edge_voice_key" not in st.session_state:
    st.session_state.edge_voice_key = list(EDGE_VOICES.keys())[0]
if "gemini_voice_key" not in st.session_state:
    st.session_state.gemini_voice_key = list(GEMINI_VOICES.keys())[0]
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
    .stApp { background-color: #FAF6F0; color: #241F1B; }
    .block-container { max-width: 1080px !important; padding: 1rem 1rem 3rem 1rem !important; }
    .jv-topbar {
        background: #FFFFFF; border: 1px solid #E2D9CE; border-radius: 20px;
        padding: 14px 20px; margin-bottom: 16px;
        display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px;
    }
    .jv-title { font-size: 1.65rem; font-weight: 800; margin: 0; color: #241F1B; }
    .jv-sub { font-size: 0.82rem; color: #6B625A; margin: 2px 0 0 0; }
    .jv-pill {
        background: #E3EFEF; color: #2D5A5E; font-size: 0.72rem; font-weight: 700;
        padding: 6px 12px; border-radius: 999px;
    }
    .jv-label {
        font-size: 0.76rem; font-weight: 700; color: #6B625A;
        text-transform: uppercase; letter-spacing: 0.05em; margin: 6px 0 6px 2px;
    }
    .stTextArea textarea {
        background: #FFFFFF !important; border: 1px solid #D7CCC0 !important;
        border-radius: 18px !important; padding: 14px !important; color: #241F1B !important;
    }
    .jv-kpi-row { display: flex; gap: 8px; margin: 10px 0 12px 0; flex-wrap: wrap; }
    .jv-kpi {
        flex: 1; min-width: 78px; background: #FFFFFF; border: 1px solid #E2D9CE;
        border-radius: 14px; padding: 9px; text-align: center;
    }
    .jv-kpi-val { font-size: 1.02rem; font-weight: 800; color: #241F1B; }
    .jv-kpi-lbl { font-size: 0.66rem; color: #6B625A; text-transform: uppercase; }
    .jv-panel {
        background: #FFFFFF; border: 1px solid #E2D9CE; border-radius: 20px; padding: 16px;
    }
    .jv-note {
        background: #FCEAE4; border: 1px solid #F0C4B4; border-radius: 12px;
        padding: 9px 12px; font-size: 0.8rem; color: #5C2B1B; margin: 8px 0 12px 0;
    }
    div.stButton > button[kind="primary"] {
        background: #D84A27 !important; border: 1px solid #D84A27 !important;
        color: #FFFFFF !important; font-weight: 700 !important; border-radius: 14px !important;
        padding: 0.68rem 1rem !important;
    }
    .jv-player {
        background: #FFFFFF; border: 1.5px solid #2D5A5E; border-radius: 20px;
        padding: 16px; margin-top: 14px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="jv-topbar">
        <div>
            <p class="jv-title">🎙️ Jeni Voice Studio</p>
            <p class="jv-sub">All-in-One Tamil TTS Dashboard • Mobile & Desktop</p>
        </div>
        <div class="jv-pill">● NO QUOTA DEFAULT</div>
    </div>
    """,
    unsafe_allow_html=True,
)

left, right = st.columns([1.45, 1], gap="large")

with left:
    st.markdown('<div class="jv-label">Tamil Script</div>', unsafe_allow_html=True)
    st.text_area(
        "Tamil Script",
        key="script",
        height=230,
        placeholder="உங்கள் தமிழ் உரையை இங்கே தட்டச்சு செய்யவும்...",
        label_visibility="collapsed",
    )

    script_val = st.session_state.script.strip()
    chunks = split_text(script_val) if script_val else []
    words = len(script_val.split()) if script_val else 0
    chars = len(script_val)
    est_sec = max(1, round(chars / 35 / max(st.session_state.speed, 0.5))) if chars else 0

    st.markdown(
        f"""
        <div class="jv-kpi-row">
            <div class="jv-kpi"><div class="jv-kpi-val">{words}</div><div class="jv-kpi-lbl">Words</div></div>
            <div class="jv-kpi"><div class="jv-kpi-val">{chars}</div><div class="jv-kpi-lbl">Chars</div></div>
            <div class="jv-kpi"><div class="jv-kpi-val">~{est_sec}s</div><div class="jv-kpi-lbl">Est.</div></div>
            <div class="jv-kpi"><div class="jv-kpi-val">{len(chunks)}</div><div class="jv-kpi-lbl">Parts</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="jv-label">Quick Samples</div>', unsafe_allow_html=True)
    q1, q2, q3, q4 = st.columns(4)
    if q1.button("Welcome", use_container_width=True):
        st.session_state.script = QUICK_SAMPLES["Welcome"]
        st.rerun()
    if q2.button("Devotional", use_container_width=True):
        st.session_state.script = QUICK_SAMPLES["Devotional"]
        st.rerun()
    if q3.button("Story", use_container_width=True):
        st.session_state.script = QUICK_SAMPLES["Story"]
        st.rerun()
    if q4.button("↺ Clear", use_container_width=True):
        st.session_state.script = ""
        st.session_state.pop("mp3", None)
        st.session_state.pop("wav", None)
        st.rerun()

with right:
    st.markdown('<div class="jv-panel">', unsafe_allow_html=True)

    st.markdown('<div class="jv-label" style="margin-top:0;">Voice Engine</div>', unsafe_allow_html=True)
    engines = ["Edge Neural (Free)", "gTTS (Fallback)", "Gemini Studio (Quota)"]
    st.session_state.engine = st.selectbox(
        "Engine",
        engines,
        index=engines.index(st.session_state.engine),
        label_visibility="collapsed",
    )

    if st.session_state.engine == "Edge Neural (Free)":
        st.markdown('<div class="jv-label">Tamil Voice</div>', unsafe_allow_html=True)
        st.session_state.edge_voice_key = st.selectbox(
            "Edge Voice",
            list(EDGE_VOICES.keys()),
            index=list(EDGE_VOICES.keys()).index(st.session_state.edge_voice_key),
            label_visibility="collapsed",
        )
        vinfo = EDGE_VOICES[st.session_state.edge_voice_key]
        st.markdown(f'<div class="jv-note"><b>{vinfo["tag"]}:</b> {vinfo["desc"]}</div>', unsafe_allow_html=True)
    elif st.session_state.engine == "Gemini Studio (Quota)":
        st.markdown('<div class="jv-label">Gemini Voice</div>', unsafe_allow_html=True)
        st.session_state.gemini_voice_key = st.selectbox(
            "Gemini Voice",
            list(GEMINI_VOICES.keys()),
            index=list(GEMINI_VOICES.keys()).index(st.session_state.gemini_voice_key),
            label_visibility="collapsed",
        )
        st.markdown('<div class="jv-label">Style</div>', unsafe_allow_html=True)
        st.session_state.style = st.selectbox(
            "Style",
            list(STYLES.keys()),
            index=list(STYLES.keys()).index(st.session_state.style),
            label_visibility="collapsed",
        )
    else:
        st.markdown('<div class="jv-note"><b>gTTS:</b> Basic Tamil Google Translate speech (MP3).</div>', unsafe_allow_html=True)

    st.markdown('<div class="jv-label">Tuning Profiles</div>', unsafe_allow_html=True)
    p1, p2, p3, p4 = st.columns(4)
    for col, (pname, (sp, pi)) in zip((p1, p2, p3, p4), PROFILES.items()):
        if col.button(pname, key=f"prof_{pname}", use_container_width=True):
            st.session_state.speed = sp
            st.session_state.pitch = pi
            st.rerun()

    st.session_state.speed = st.slider(
        f"Speed ({st.session_state.speed:.2f}x)", 0.70, 1.50, float(st.session_state.speed), 0.05
    )
    st.session_state.pitch = st.slider(
        f"Pitch ({st.session_state.pitch:.2f})", 0.70, 1.50, float(st.session_state.pitch), 0.05
    )

    st.write("")
    if st.button("▶  Generate Audio", type="primary", use_container_width=True, disabled=not chunks):
        bar = st.progress(0.0, "Starting...")
        try:
            if st.session_state.engine == "Edge Neural (Free)":
                voice_id = EDGE_VOICES[st.session_state.edge_voice_key]["voice"]
                mp3_bytes = generate_edge_mp3(
                    chunks, voice_id, st.session_state.speed, st.session_state.pitch, bar
                )
                st.session_state.mp3 = mp3_bytes
                st.session_state.pop("wav", None)
            elif st.session_state.engine == "gTTS (Fallback)":
                st.session_state.mp3 = generate_gtts_mp3(chunks, st.session_state.speed, bar)
                st.session_state.pop("wav", None)
            else:
                voice_name = GEMINI_VOICES[st.session_state.gemini_voice_key]
                mp3_bytes, wav_bytes = generate_gemini_mp3(
                    chunks, voice_name, st.session_state.style, st.session_state.speed, st.session_state.pitch, bar
                )
                st.session_state.mp3 = mp3_bytes
                st.session_state.wav = wav_bytes
            st.toast("Audio ready!", icon="✅")
        except Exception as err:
            st.warning(format_err(err))
        finally:
            bar.empty()

    st.markdown("</div>", unsafe_allow_html=True)

if "mp3" in st.session_state:
    st.markdown('<div class="jv-player">', unsafe_allow_html=True)
    st.markdown('<div class="jv-label" style="margin-top:0;color:#2D5A5E;">Ready to Play & Download</div>', unsafe_allow_html=True)
    st.audio(st.session_state.mp3, format="audio/mpeg")
    if "wav" in st.session_state:
        d1, d2 = st.columns(2)
        d1.download_button("⬇️ Download MP3", st.session_state.mp3, "jeni_voice.mp3", "audio/mpeg", use_container_width=True)
        d2.download_button("⬇️ Download WAV", st.session_state.wav, "jeni_voice.wav", "audio/wav", use_container_width=True)
    else:
        st.download_button("⬇️ Download MP3", st.session_state.mp3, "jeni_voice.mp3", "audio/mpeg", use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)
