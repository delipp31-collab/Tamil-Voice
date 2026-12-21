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
    prompt = f"{style}\n\nRead the following text aloud exactly as written, with no extra commentary:\n{text}"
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


st.set_page_config(page_title="Tamil Voice Studio", page_icon="🎙️")
st.title("Tamil Voice Studio")

# The page is public, so a password protects your free quota.
if st.text_input("Password", type="password") != st.secrets["APP_PASSWORD"]:
    st.stop()

text = st.text_area("Tamil Script", height=250)
voice = st.selectbox("Voice", list(VOICES))
style = st.selectbox("Style", list(STYLES))
chunks = split_text(text)
st.caption(f"{len(text.strip())} characters · {len(chunks)} voice request(s)")

if st.button("Generate MP3", type="primary", disabled=not chunks):
    st.session_state.pop("audio", None)
    bar = st.progress(0.0, "Generating...")
    try:
        client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
        parts = []
        for i, chunk in enumerate(chunks):
            bar.progress(i / len(chunks), f"Part {i + 1} of {len(chunks)}...")
            parts.append(speak(client, chunk, VOICES[voice], STYLES[style]))
        st.session_state["audio"] = to_mp3(b"".join(parts))
    except Exception as err:
        st.error(f"Audio generation failed: {err}")
    bar.empty()

if "audio" in st.session_state:
    st.audio(st.session_state["audio"], format="audio/mpeg")
    st.download_button("Download MP3", st.session_state["audio"], "tamil_voice.mp3", "audio/mpeg")
