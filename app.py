import io
import wave
import lameenc
import streamlit as st
from google import genai
from google.genai import types

MODEL = "gemini-3.1-flash-tts-preview"
MAX_CHARS = 1500
RATE = 24000

VOICE_CATALOG = [
    {
        "id": "Sulafat",
        "name": "Sulafat",
        "tag": "Warm",
        "match": True,
        "desc": "Tender, calm female voice ideal for heartfelt Tamil narration and prayer.",
    },
    {
        "id": "Vindemiatrix",
        "name": "Vindemiatrix",
        "tag": "Gentle",
        "match": True,
        "desc": "Soft, serene middle register with peaceful phrasing.",
    },
    {
        "id": "Aoede",
        "name": "Aoede",
        "tag": "Natural",
        "match": False,
        "desc": "Relaxed, conversational human cadence for everyday Tamil & English.",
    },
    {
        "id": "Leda",
        "name": "Leda",
        "tag": "Youthful",
        "match": False,
        "desc": "Light, youthful higher-register female voice.",
    },
    {
        "id": "Kore",
        "name": "Kore",
        "tag": "Clear",
        "match": False,
        "desc": "Crisp, steady female voice for announcements and readings.",
    },
]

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


def generate_audio(script_text, api_key):
    chunks = split_text(script_text)
    if not chunks:
        return False
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(api_version="v1beta"),
    )
    parts = []
    bar = st.progress(0.0, "Generating voice...")
    for i, chunk in enumerate(chunks):
        bar.progress(i / len(chunks), f"Part {i + 1} of {len(chunks)}...")
        parts.append(
            speak(
                client,
                chunk,
                st.session_state.voice_id,
                STYLES[st.session_state.style],
                st.session_state.speed,
                st.session_state.pitch,
            )
        )
    pcm = b"".join(parts)
    st.session_state.pcm = pcm
    st.session_state.mp3 = to_mp3(pcm)
    st.session_state.wav = to_wav(pcm)
    bar.empty()
    return True


st.set_page_config(
    page_title="Jeni Voice • Voice Studio",
    page_icon="🎙️",
    layout="centered",
    initial_sidebar_state="collapsed",
)

if "tab" not in st.session_state:
    st.session_state.tab = "Speak"
if "mode" not in st.session_state:
    st.session_state.mode = "Studio Neural"
if "voice_id" not in st.session_state:
    st.session_state.voice_id = "Vindemiatrix"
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
        max-width: 440px !important;
        padding-top: 1rem !important;
        padding-bottom: 5.5rem !important;
        background-color: #FAF6F0;
    }
    .jv-header {
        display: flex;
        align-items: flex-start;
        justify-content: space-between;
        margin-bottom: 14px;
    }
    .jv-title {
        font-size: 1.9rem;
        font-weight: 700;
        color: #241F1B;
        margin: 0;
        line-height: 1.1;
        letter-spacing: -0.02em;
    }
    .jv-sub {
        font-size: 0.85rem;
        color: #6B625A;
        margin-top: 4px;
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    }
    .jv-ready {
        background-color: #E7E3DC;
        color: #2D5A5E;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        padding: 6px 12px;
        border-radius: 999px;
        display: inline-flex;
        align-items: center;
        gap: 6px;
        margin-top: 6px;
    }
    .jv-dot {
        width: 7px;
        height: 7px;
        background-color: #2D5A5E;
        border-radius: 50%;
        display: inline-block;
    }
    div.stButton > button {
        border-radius: 999px !important;
        border: 1px solid #C9BEB2 !important;
        background-color: #FFFFFF !important;
        color: #241F1B !important;
        font-weight: 600 !important;
        font-size: 0.86rem !important;
        padding: 0.45rem 0.75rem !important;
        transition: all 0.15s ease !important;
        box-shadow: none !important;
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
        padding: 0.72rem 1rem !important;
        border-radius: 999px !important;
    }
    div.stButton > button[kind="primary"]:hover {
        background-color: #C23F1F !important;
        color: #FFFFFF !important;
    }
    div.stDownloadButton > button {
        border-radius: 16px !important;
        border: 1px solid #2D5A5E !important;
        background-color: #FFFFFF !important;
        color: #2D5A5E !important;
        font-weight: 700 !important;
        font-size: 0.86rem !important;
        width: 100%;
    }
    .stTextArea textarea {
        background-color: #FAF6F0 !important;
        border: 1px solid #D7CCC0 !important;
        border-radius: 20px !important;
        padding: 18px !important;
        color: #241F1B !important;
        font-size: 1.05rem !important;
        line-height: 1.6 !important;
    }
    .stTextArea textarea:focus {
        border-color: #D84A27 !important;
        box-shadow: 0 0 0 1px #D84A27 !important;
    }
    .jv-meta {
        display: flex;
        justify-content: space-between;
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        font-size: 0.76rem;
        color: #6B625A;
        padding: 4px 10px 12px 10px;
    }
    .jv-info-card {
        background-color: #FAF6F0;
        border: 1px solid #D7CCC0;
        border-radius: 16px;
        padding: 10px 14px;
        margin-bottom: 12px;
    }
    .jv-info-label {
        font-size: 0.72rem;
        color: #6B625A;
        margin: 0;
    }
    .jv-info-val {
        font-size: 0.88rem;
        font-weight: 600;
        color: #241F1B;
        margin: 2px 0 0 0;
    }
    .jv-banner {
        background-color: #DCEEF2;
        color: #1F3D40;
        border-radius: 14px;
        padding: 12px 14px;
        font-size: 0.82rem;
        line-height: 1.4;
        margin: 12px 0 14px 0;
    }
    .jv-voice-card {
        background-color: #FFFFFF;
        border: 1px solid #DDD4C9;
        border-radius: 18px;
        padding: 14px 16px;
        margin-bottom: 4px;
    }
    .jv-voice-card.active {
        background-color: #FCEAE4;
        border: 1.5px solid #D84A27;
    }
    .jv-voice-name {
        font-size: 1.05rem;
        font-weight: 700;
        color: #241F1B;
        margin-right: 8px;
    }
    .jv-tag-blue {
        background-color: #DCEEF2;
        color: #2D5A5E;
        font-size: 0.7rem;
        font-weight: 700;
        padding: 3px 8px;
        border-radius: 999px;
        margin-right: 4px;
    }
    .jv-tag-amber {
        background-color: #FCE7CA;
        color: #9A5B13;
        font-size: 0.7rem;
        font-weight: 700;
        padding: 3px 8px;
        border-radius: 999px;
    }
    .jv-voice-desc {
        font-size: 0.83rem;
        color: #5C534B;
        margin: 6px 0 0 0;
        line-height: 1.35;
    }
    .jv-section-title {
        font-size: 0.92rem;
        font-weight: 600;
        color: #4A423C;
        margin: 14px 0 6px 2px;
    }
    .jv-card-box {
        background-color: #FFFFFF;
        border: 1px solid #DDD4C9;
        border-radius: 20px;
        padding: 16px;
        margin: 14px 0;
    }
    .jv-slider-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 2px;
    }
    .jv-val-pill {
        background-color: #F6ECE6;
        color: #D84A27;
        font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
        font-size: 0.8rem;
        font-weight: 700;
        padding: 3px 10px;
        border-radius: 999px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

api_key = st.secrets.get("GEMINI_API_KEY")
if not api_key:
    st.error("Missing GEMINI_API_KEY in Streamlit Secrets.")
    st.stop()


def get_voice_info(vid):
    for v in VOICE_CATALOG:
        if v["id"] == vid:
            return v
    return VOICE_CATALOG[1]


active_voice = get_voice_info(st.session_state.voice_id)


def render_mode_toggle():
    c1, c2 = st.columns(2)
    with c1:
        label = "✓ Studio Neural" if st.session_state.mode == "Studio Neural" else "Studio Neural"
        if st.button(label, key="mode_neural", use_container_width=True):
            st.session_state.mode = "Studio Neural"
            st.rerun()
    with c2:
        label = "✓ On-Device" if st.session_state.mode == "On-Device" else "On-Device"
        if st.button(label, key="mode_device", use_container_width=True):
            st.session_state.mode = "On-Device"
            st.rerun()


if st.session_state.tab == "Speak":
    st.markdown(
        """
        <div class="jv-header">
            <div>
                <p class="jv-title">Jeni Voice</p>
                <p class="jv-sub">Voice Studio</p>
            </div>
            <div class="jv-ready"><span class="jv-dot"></span> READY</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    render_mode_toggle()
    st.write("")

    st.text_area(
        "SCRIPT",
        key="script",
        height=190,
        placeholder="உங்கள் தமிழ் உரையை இங்கே தட்டச்சு செய்யவும்...",
    )

    script_val = st.session_state.script.strip()
    words = len(script_val.split()) if script_val else 0
    chars = len(script_val)
    est_sec = max(1, round(chars / 35 / max(st.session_state.speed, 0.5))) if chars else 0

    st.markdown(
        f'<div class="jv-meta"><span>{words} words · {chars} chars</span><span>~{est_sec}s</span></div>',
        unsafe_allow_html=True,
    )

    p1, p2 = st.columns(2)
    with p1:
        st.markdown(
            f"""
            <div class="jv-info-card">
                <p class="jv-info-label">Voice</p>
                <p class="jv-info-val">{active_voice['name']} · {active_voice['tag']}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with p2:
        st.markdown(
            f"""
            <div class="jv-info-card">
                <p class="jv-info-label">Speed</p>
                <p class="jv-info-val">{st.session_state.style} · {st.session_state.speed:.2f}x</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('<div class="jv-section-title">Delivery style</div>', unsafe_allow_html=True)
    style_cols = st.columns(4)
    style_names = ["Devotional", "Warm story", "Everyday", "Calm"]
    for col, sname in zip(style_cols, style_names):
        with col:
            lbl = f"● {sname}" if st.session_state.style == sname else sname
            if st.button(lbl, key=f"style_{sname}", use_container_width=True):
                st.session_state.style = sname
                st.rerun()

    st.markdown('<div class="jv-section-title">Quick samples</div>', unsafe_allow_html=True)
    q1, q2, q3 = st.columns(3)
    for col, (qname, qtext) in zip((q1, q2, q3), QUICK_SAMPLES.items()):
        with col:
            if st.button(qname, key=f"sample_{qname}", use_container_width=True):
                st.session_state.script = qtext
                st.rerun()

    st.write("")
    a1, a2, a3 = st.columns([1, 2.6, 1.4])
    with a1:
        if st.button("↺", key="btn_reset", help="Clear script", use_container_width=True):
            st.session_state.script = ""
            st.session_state.pop("mp3", None)
            st.session_state.pop("wav", None)
            st.rerun()
    with a2:
        if st.button("▶  Speak", type="primary", use_container_width=True, disabled=not script_val):
            try:
                if generate_audio(script_val, api_key):
                    st.toast("Audio ready!", icon="✅")
            except Exception as err:
                st.error(f"Audio generation failed: {err}")
    with a3:
        if "mp3" in st.session_state:
            st.download_button(
                "↓ MP3",
                st.session_state.mp3,
                "jeni_voice.mp3",
                "audio/mpeg",
                use_container_width=True,
            )
        else:
            st.button("↓ MP3", disabled=True, use_container_width=True)

    if "mp3" in st.session_state:
        st.write("")
        st.audio(st.session_state.mp3, format="audio/mpeg")


elif st.session_state.tab == "Voices":
    st.markdown(
        """
        <div class="jv-header">
            <div>
                <p class="jv-title">Voices</p>
                <p class="jv-sub">Studio neural voices</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    render_mode_toggle()

    st.markdown(
        """
        <div class="jv-banner">
            Natural neural voices styled for warm, calm Tamil female narration
            (not an exact clone of a specific person's recording).
        </div>
        """,
        unsafe_allow_html=True,
    )

    for v in VOICE_CATALOG:
        is_active = v["id"] == st.session_state.voice_id
        card_cls = "jv-voice-card active" if is_active else "jv-voice-card"
        match_html = '<span class="jv-tag-amber">Warm match</span>' if v["match"] else ""
        check_html = ' &nbsp;<span style="color:#D84A27;font-weight:800;">●</span>' if is_active else ""
        st.markdown(
            f"""
            <div class="{card_cls}">
                <div>
                    <span class="jv-voice-name">{v['name']}</span>
                    <span class="jv-tag-blue">{v['tag']}</span>
                    {match_html}{check_html}
                </div>
                <p class="jv-voice-desc">{v['desc']}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        btn_lbl = f"✓ Selected ({v['name']})" if is_active else f"Select {v['name']}"
        if st.button(btn_lbl, key=f"pick_{v['id']}", use_container_width=True):
            st.session_state.voice_id = v["id"]
            st.rerun()


else:
    st.markdown(
        """
        <div class="jv-header">
            <div>
                <p class="jv-title">Tune</p>
                <p class="jv-sub">Shape pacing, pitch, and studio behavior</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div style="border-radius:18px;overflow:hidden;border:1px solid #E5DDD2;background:#F5EFE6;margin-bottom:14px;">
            <svg viewBox="0 0 400 72" width="100%" height="72" xmlns="http://www.w3.org/2000/svg">
                <path d="M0,36 C45,10 90,62 140,36 C190,10 235,62 285,36 C335,10 370,54 400,36"
                      fill="none" stroke="#2D5A5E" stroke-width="3" opacity="0.85"/>
                <path d="M0,36 C55,58 100,14 155,36 C210,58 255,14 310,36 C355,52 380,22 400,36"
                      fill="none" stroke="#D84A27" stroke-width="2.5" opacity="0.85"/>
                <path d="M0,36 C65,24 120,48 180,36 C240,24 295,48 355,36 C375,32 390,34 400,36"
                      fill="none" stroke="#9B8E82" stroke-width="1.2" opacity="0.6"/>
            </svg>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="jv-section-title">Voice profiles</div>', unsafe_allow_html=True)
    pc1, pc2, pc3, pc4 = st.columns(4)
    for col, (pname, (pspeed, ppitch)) in zip((pc1, pc2, pc3, pc4), PROFILES.items()):
        with col:
            if st.button(pname, key=f"prof_{pname}", use_container_width=True):
                st.session_state.speed = pspeed
                st.session_state.pitch = ppitch
                st.rerun()

    st.markdown('<div class="jv-card-box"><div style="font-weight:700;font-size:1rem;margin-bottom:10px;">Prosody controls</div>', unsafe_allow_html=True)

    st.markdown(
        f'<div class="jv-slider-head"><b>Speed</b><span class="jv-val-pill">{st.session_state.speed:.2f}x</span></div>',
        unsafe_allow_html=True,
    )
    st.session_state.speed = st.slider(
        "Speed", 0.70, 1.50, float(st.session_state.speed), 0.05, label_visibility="collapsed"
    )

    st.markdown(
        f'<div class="jv-slider-head"><b>Pitch</b><span class="jv-val-pill">{st.session_state.pitch:.2f}</span></div>',
        unsafe_allow_html=True,
    )
    st.session_state.pitch = st.slider(
        "Pitch", 0.70, 1.50, float(st.session_state.pitch), 0.05, label_visibility="collapsed"
    )

    st.write("")
    if st.button("▶  Test current tuning", type="primary", use_container_width=True):
        try:
            test_text = st.session_state.script.strip() or QUICK_SAMPLES["Welcome"]
            if generate_audio(test_text, api_key):
                st.toast("Tuning preview ready!", icon="✅")
        except Exception as err:
            st.error(f"Preview failed: {err}")

    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown(
        """
        <div class="jv-card-box">
            <div style="font-weight:700;font-size:0.98rem;margin-bottom:4px;">Export audio file</div>
            <div style="font-size:0.82rem;color:#6B625A;margin-bottom:10px;">
                Synthesize your current script into a shareable MP3 or uncompressed WAV recording.
            </div>
        """,
        unsafe_allow_html=True,
    )
    if "wav" in st.session_state:
        ec1, ec2 = st.columns(2)
        with ec1:
            st.download_button(
                "↓ Download MP3",
                st.session_state.mp3,
                "jeni_voice.mp3",
                "audio/mpeg",
                use_container_width=True,
            )
        with ec2:
            st.download_button(
                "↓ Download WAV",
                st.session_state.wav,
                "jeni_voice.wav",
                "audio/wav",
                use_container_width=True,
            )
    else:
        st.caption("Tap Speak or Test current tuning first to export.")
    st.markdown("</div>", unsafe_allow_html=True)


st.markdown("---")
n1, n2, n3 = st.columns(3)
with n1:
    lbl = "● Speak" if st.session_state.tab == "Speak" else "Speak"
    if st.button(lbl, key="nav_speak", use_container_width=True):
        st.session_state.tab = "Speak"
        st.rerun()
with n2:
    lbl = "● Voices" if st.session_state.tab == "Voices" else "Voices"
    if st.button(lbl, key="nav_voices", use_container_width=True):
        st.session_state.tab = "Voices"
        st.rerun()
with n3:
    lbl = "● Tune" if st.session_state.tab == "Tune" else "Tune"
    if st.button(lbl, key="nav_tune", use_container_width=True):
        st.session_state.tab = "Tune"
        st.rerun()
