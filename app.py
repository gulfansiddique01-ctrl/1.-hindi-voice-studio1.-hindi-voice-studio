import os
import uuid
import contextlib
import subprocess
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import edge_tts
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR = os.path.join(BASE_DIR, "media", "audio")
VIDEO_DIR = os.path.join(BASE_DIR, "media", "videos")
os.makedirs(AUDIO_DIR, exist_ok=True)
os.makedirs(VIDEO_DIR, exist_ok=True)

mcp = FastMCP(
    "HindiVoiceVideoStudio",
    stateless_http=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False)
)

MALE_ACTORS = [
    ("Kabir - Deep Heavy Bass (Trailer/Motivational)", "hi-IN-MadhurNeural", -12, -6, 0.87),
    ("Aarav - Smooth Radio RJ (Warm & Clear)", "en-US-AndrewMultilingualNeural", -4, 2, 0.94),
    ("Vikram - Mature Storyteller (Calm Baritone)", "en-US-BrianMultilingualNeural", -8, -4, 0.90),
    ("Rohan - Energetic Young YouTuber", "en-IN-PrabhatNeural", 4, 8, 1.04),
    ("Arjun - Crisp News Anchor (Authoritative)", "hi-IN-MadhurNeural", -2, 4, 0.97),
    ("Dev - Husky & Dramatic Narrator", "en-GB-RyanNeural", -10, -5, 0.89),
    ("Siddharth - Friendly Tech Reviewer", "en-US-AndrewMultilingualNeural", 2, 5, 1.02),
    ("Aditya - Soft Romantic / Emotional", "hi-IN-MadhurNeural", -5, -7, 0.95),
    ("Karan - Bold & Intense Villain/Action", "en-US-BrianMultilingualNeural", -14, -3, 0.85),
    ("Varun - Casual Conversational Bro", "en-IN-PrabhatNeural", 0, 3, 0.99),
]

FEMALE_ACTORS = [
    ("Aarohi - Sweet & Melodious (Natural Hindi)", "hi-IN-SwaraNeural", 0, 0, 1.00),
    ("Kavya - Warm Storyteller (Deep & Calm)", "en-US-AvaMultilingualNeural", -6, -4, 0.93),
    ("Ananya - Energetic Reel / Shorts Creator", "en-IN-NeerjaNeural", 5, 8, 1.05),
    ("Meera - Soft Emotional & Caring", "en-US-EmmaMultilingualNeural", -3, -6, 0.96),
    ("Diya - Crisp Corporate & News Presenter", "hi-IN-SwaraNeural", -2, 4, 0.98),
    ("Riya - Bubbly & Playful Young Girl", "en-IN-NeerjaNeural", 8, 9, 1.07),
    ("Nandini - Royal & Poetic Narrator", "en-US-AvaMultilingualNeural", -8, -5, 0.91),
    ("Tara - Bright & Friendly Explainer", "en-US-EmmaMultilingualNeural", 3, 5, 1.03),
]

KID_ACTORS = [
    ("Chintu - Cute Energetic Boy (6 yrs)", "hi-IN-MadhurNeural", 24, 8, 1.24),
    ("Aarush - Sweet Innocent Boy (8 yrs)", "en-IN-PrabhatNeural", 20, 5, 1.20),
    ("Kanha - Playful Naughty Kid Boy", "en-US-AndrewMultilingualNeural", 22, 10, 1.22),
    ("Chutki - Cute Little Girl (5 yrs)", "hi-IN-SwaraNeural", 22, 7, 1.23),
    ("Pihu - Sweet Story-Listening Girl (7 yrs)", "en-IN-NeerjaNeural", 18, 4, 1.19),
    ("Pari - Bubbly Cartoon Kid Girl", "en-US-EmmaMultilingualNeural", 20, 9, 1.21),
]

CUSTOM_VOICES = {}
for label, base, pitch, rate, formant in MALE_ACTORS:
    CUSTOM_VOICES[label] = {"category": "Male", "base": base, "pitch": pitch, "rate": rate, "formant": formant}
for label, base, pitch, rate, formant in FEMALE_ACTORS:
    CUSTOM_VOICES[label] = {"category": "Female", "base": base, "pitch": pitch, "rate": rate, "formant": formant}
for label, base, pitch, rate, formant in KID_ACTORS:
    CUSTOM_VOICES[label] = {"category": "Kids", "base": base, "pitch": pitch, "rate": rate, "formant": formant}

EXPRESSIONS = {
    "Neutral": {"pitch_mod": 0, "rate_mod": 0},
    "Happy / Cheerful": {"pitch_mod": 5, "rate_mod": 7},
    "Excited / Energetic": {"pitch_mod": 9, "rate_mod": 12},
    "Sad / Emotional": {"pitch_mod": -5, "rate_mod": -9},
    "Angry / Intense": {"pitch_mod": 3, "rate_mod": 10},
    "Whispering / Soft": {"pitch_mod": -4, "rate_mod": -10},
}

async def synthesize_clean_audio(text: str, voice_label: str, expression: str = "Neutral") -> str:
    v_cfg = CUSTOM_VOICES.get(voice_label, list(CUSTOM_VOICES.values())[0])
    exp_cfg = EXPRESSIONS.get(expression, {"pitch_mod": 0, "rate_mod": 0})
    final_pitch = v_cfg["pitch"] + exp_cfg["pitch_mod"]
    final_rate = v_cfg["rate"] + exp_cfg["rate_mod"]

    file_id = str(uuid.uuid4())[:8]
    raw_mp3 = os.path.join(AUDIO_DIR, f"raw_{file_id}.mp3")
    clean_mp3 = os.path.join(AUDIO_DIR, f"voice_{file_id}.mp3")

    communicate = edge_tts.Communicate(text, v_cfg["base"], rate=f"{final_rate:+d}%", pitch=f"{final_pitch:+d}Hz")
    await communicate.save(raw_mp3)

    f_val = v_cfg["formant"]
    tempo_fix = round(1.0 / f_val, 4)
    af = f"asetrate=48000*{f_val},aresample=48000,atempo={tempo_fix},highpass=f=75,equalizer=f=2800:width_type=h:width=900:g=3,acompressor=threshold=-18dB:ratio=2.5,loudnorm"

    cmd = ["ffmpeg", "-y", "-i", raw_mp3, "-af", af, "-ar", "48000", "-b:a", "192k", clean_mp3]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if res.returncode == 0 and os.path.exists(clean_mp3):
        if os.path.exists(raw_mp3):
            os.remove(raw_mp3)
        return f"voice_{file_id}.mp3"
    return f"raw_{file_id}.mp3"

def create_video_from_audio(audio_filename: str) -> str:
    audio_full = os.path.join(AUDIO_DIR, audio_filename)
    vid_id = str(uuid.uuid4())[:8]
    out_name = f"video_{vid_id}.mp4"
    out_vid = os.path.join(VIDEO_DIR, out_name)

    cmd = ["ffmpeg", "-y", "-i", audio_full, "-filter_complex", "[0:a]showwaves=s=1280x720:mode=cline:colors=0x38bdf8|0x818cf8:rate=30,format=yuv420p[v]", "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-c:a", "aac", "-b:a", "192k", out_vid]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_name

@mcp.tool()
def list_hindi_voices(category: str = "all") -> list[str]:
    """List distinct ElevenLabs-style Hindi/Hinglish AI voices. Categories: 'Male', 'Female', 'Kids', or 'all'."""
    if category.lower() == "all":
        return list(CUSTOM_VOICES.keys())
    return [k for k, v in CUSTOM_VOICES.items() if category.lower() in v["category"].lower()]

@mcp.tool()
async def generate_hindi_voice(text: str, voice_name: str = "Kabir - Deep Heavy Bass (Trailer/Motivational)", expression: str = "Neutral") -> dict:
    """Generate distinct studio-quality Hindi voiceover with a 1-click direct download link."""
    host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    fname = await synthesize_clean_audio(text, voice_name, expression)
    return {
        "status": "success",
        "voice_used": voice_name,
        "one_click_download_mp3": f"https://{host}/dl/audio/{fname}"
    }

@mcp.tool()
async def auto_create_hindi_voice_video(text: str, voice_name: str = "Kabir - Deep Heavy Bass (Trailer/Motivational)", expression: str = "Excited / Energetic") -> dict:
    """Generate distinct Hindi voiceover AND create a ready-to-download MP4 video."""
    host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    audio_fname = await synthesize_clean_audio(text, voice_name, expression)
    video_fname = create_video_from_audio(audio_fname)
    return {
        "status": "success",
        "voice_used": voice_name,
        "one_click_download_mp3": f"https://{host}/dl/audio/{audio_fname}",
        "one_click_download_mp4": f"https://{host}/dl/videos/{video_fname}"
    }

mcp_http = mcp.streamable_http_app()

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield

app = FastAPI(title="Hindi AI Voice & Video Studio", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)

app.mount("/media", StaticFiles(directory=os.path.join(BASE_DIR, "media")), name="media")

@app.get("/dl/{folder}/{filename}")
def direct_download(folder: str, filename: str):
    file_path = os.path.join(BASE_DIR, "media", folder, filename)
    return FileResponse(path=file_path, filename=filename, media_type="application/octet-stream")

@app.get("/")
def home(request: Request):
    host = request.headers.get("host", "https://onrender.com")
    return {
        "status": "LIVE & RUNNING (Multi-Actor Edition)",
        "voices_available": list(CUSTOM_VOICES.keys()),
        "claude_mcp_url": f"https://{host}/mcp"
    }

app.mount("/", mcp_http)
