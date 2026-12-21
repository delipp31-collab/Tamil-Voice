import io
from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
import edge_tts

app = FastAPI()

HTML_PAGE = """<!DOCTYPE html>
<html lang="ta">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Tamil Voice Studio</title>
  <style>
    * { box-sizing: border-box; font-family: system-ui, -apple-system, sans-serif; }
    body {
      margin: 0; padding: 20px; background: #0f1115; color: #f3f4f6;
      display: flex; justify-content: center; min-height: 100vh;
    }
    .card {
      width: 100%; max-width: 680px; background: #181b22;
      border: 1px solid #2a2f3a; border-radius: 16px; padding: 24px;
      box-shadow: 0 12px 32px rgba(0,0,0,0.4); height: fit-content;
    }
    h1 { margin: 0 0 6px; font-size: 22px; font-weight: 600; }
    p.sub { margin: 0 0 20px; color: #9ca3af; font-size: 14px; }
    label { display: block; font-size: 13px; color: #d1d5db; margin-bottom: 6px; }
    textarea {
      width: 100%; min-height: 190px; padding: 14px; border-radius: 12px;
      border: 1px solid #323846; background: #101318; color: #fff;
      font-size: 16px; line-height: 1.6; resize: vertical;
    }
    textarea:focus, select:focus { outline: none; border-color: #6366f1; }
    .controls {
      display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 14px; margin: 16px 0 20px;
    }
    select, input[type="range"] { width: 100%; }
    select {
      padding: 10px; border-radius: 10px; border: 1px solid #323846;
      background: #101318; color: #fff; font-size: 14px;
    }
    .val { float: right; color: #818cf8; font-weight: 600; }
    button {
      width: 100%; padding: 14px; border: none; border-radius: 12px;
      background: #6366f1; color: #fff; font-size: 16px; font-weight: 600;
      cursor: pointer; transition: background 0.2s;
    }
    button:hover { background: #4f46e5; }
    button:disabled { background: #374151; cursor: not-allowed; }
    .output {
      margin-top: 22px; padding: 16px; border-radius: 12px;
      background: #101318; border: 1px solid #2a2f3a; display: none;
    }
    audio { width: 100%; margin-bottom: 12px; }
    .dl-btn {
      display: block; text-align: center; text-decoration: none;
      padding: 11px; border-radius: 10px; background: #10b981;
      color: #fff; font-weight: 600; font-size: 14px;
    }
    .dl-btn:hover { background: #059669; }
    .status { margin-top: 10px; font-size: 13px; color: #fca5a5; text-align: center; }
  </style>
</head>
<body>
  <div class="card">
    <h1>Tamil Voice Studio</h1>
    <p class="sub">Paste your Tamil text below and convert it directly to MP3.</p>

    <label for="text">Tamil Script</label>
    <textarea id="text" placeholder="உங்கள் தமிழ் வாசகங்களை இங்கே உள்ளிடவும்..."></textarea>

    <div class="controls">
      <div>
        <label for="voice">Voice</label>
        <select id="voice">
          <option value="ta-IN-PallaviNeural" selected>Pallavi (India - Calm Female)</option>
          <option value="ta-SG-VenbaNeural">Venba (Singapore - Female)</option>
          <option value="ta-LK-SaranyaNeural">Saranya (Sri Lanka - Female)</option>
          <option value="ta-MY-KaniNeural">Kani (Malaysia - Female)</option>
        </select>
      </div>
      <div>
        <label>Speed <span class="val" id="rateVal">-10%</span></label>
        <input type="range" id="rate" min="-30" max="30" value="-10" />
      </div>
      <div>
        <label>Pitch <span class="val" id="pitchVal">-2Hz</span></label>
        <input type="range" id="pitch" min="-15" max="15" value="-2" />
      </div>
    </div>

    <button id="genBtn">Generate MP3</button>
    <div id="status" class="status"></div>

    <div id="output" class="output">
      <audio id="player" controls></audio>
      <a id="downloadLink" class="dl-btn" download="tamil_voice.mp3">Download MP3</a>
    </div>
  </div>

  <script>
    const rateInput = document.getElementById('rate');
    const pitchInput = document.getElementById('pitch');
    const rateVal = document.getElementById('rateVal');
    const pitchVal = document.getElementById('pitchVal');
    const genBtn = document.getElementById('genBtn');
    const statusEl = document.getElementById('status');
    const outputEl = document.getElementById('output');
    const player = document.getElementById('player');
    const dlLink = document.getElementById('downloadLink');

    rateInput.oninput = () => rateVal.textContent = (rateInput.value >= 0 ? '+' : '') + rateInput.value + '%';
    pitchInput.oninput = () => pitchVal.textContent = (pitchInput.value >= 0 ? '+' : '') + pitchInput.value + 'Hz';

    let currentUrl = null;

    genBtn.onclick = async () => {
      const text = document.getElementById('text').value.trim();
      if (!text) { statusEl.textContent = 'Please enter some Tamil text first.'; return; }

      statusEl.textContent = '';
      genBtn.disabled = true;
      genBtn.textContent = 'Generating audio...';

      try {
        const formData = new FormData();
        formData.append('text', text);
        formData.append('voice', document.getElementById('voice').value);
        formData.append('rate', rateInput.value);
        formData.append('pitch', pitchInput.value);

        const res = await fetch('/generate', { method: 'POST', body: formData });
        if (!res.ok) throw new Error('Audio generation failed.');

        const blob = await res.blob();
        if (currentUrl) URL.revokeObjectURL(currentUrl);
        currentUrl = URL.createObjectURL(blob);

        player.src = currentUrl;
        dlLink.href = currentUrl;
        dlLink.download = `voice_${Date.now()}.mp3`;
        outputEl.style.display = 'block';
        player.play();
      } catch (err) {
        statusEl.textContent = err.message;
      } finally {
        genBtn.disabled = false;
        genBtn.textContent = 'Generate MP3';
      }
    };
  </script>
</body>
</html>
"""

@app.get("/", response_class=HTMLResponse)
async def home():
    return HTML_PAGE

@app.post("/generate")
async def generate_audio(
    text: str = Form(...),
    voice: str = Form("ta-IN-PallaviNeural"),
    rate: int = Form(-10),
    pitch: int = Form(-2),
):
    clean_text = text.strip()
    if not clean_text:
        raise HTTPException(status_code=400, detail="Text cannot be empty.")

    rate_str = f"{rate:+d}%"
    pitch_str = f"{pitch:+d}Hz"

    communicate = edge_tts.Communicate(clean_text, voice, rate=rate_str, pitch=pitch_str)
    audio_buffer = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_buffer.write(chunk["data"])

    audio_buffer.seek(0)
    return StreamingResponse(
        audio_buffer,
        media_type="audio/mpeg",
        headers={"Content-Disposition": 'attachment; filename="tamil_voice.mp3"'},
    )
