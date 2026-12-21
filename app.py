import asyncio

import edge_tts
import streamlit as st

VOICES = {
    "Pallavi (India - Calm Female)": "ta-IN-PallaviNeural",
    "Venba (Singapore - Female)": "ta-SG-VenbaNeural",
    "Saranya (Sri Lanka - Female)": "ta-LK-SaranyaNeural",
    "Kani (Malaysia - Female)": "ta-MY-KaniNeural",
}


async def synthesize(text, voice, rate, pitch):
    communicate = edge_tts.Communicate(
        text, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz"
    )
    audio = bytearray()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
    return bytes(audio)


st.set_page_config(page_title="Tamil Voice Studio", page_icon="🎙️")
st.title("Tamil Voice Studio")
st.caption("Paste your Tamil text below and convert it directly to MP3.")

text = st.text_area(
    "Tamil Script",
    height=200,
    placeholder="உங்கள் தமிழ் வாசகங்களை இங்கே உள்ளிடவும்...",
)
voice_label = st.selectbox("Voice", list(VOICES))
rate = st.slider("Speed (%)", -30, 30, -10)
pitch = st.slider("Pitch (Hz)", -15, 15, -2)

if st.button("Generate MP3", type="primary", use_container_width=True):
    if not text.strip():
        st.warning("Please enter some Tamil text first.")
    else:
        try:
            with st.spinner("Generating audio..."):
                st.session_state["audio"] = asyncio.run(
                    synthesize(text.strip(), VOICES[voice_label], rate, pitch)
                )
        except Exception as err:
            st.session_state.pop("audio", None)
            st.error(f"Audio generation failed: {err}")

if "audio" in st.session_state:
    st.audio(st.session_state["audio"], format="audio/mpeg")
    st.download_button(
        "Download MP3",
        st.session_state["audio"],
        file_name="tamil_voice.mp3",
        mime="audio/mpeg",
        use_container_width=True,
    )
