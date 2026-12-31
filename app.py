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

# 100% Adult & Deep Natural Indian Voices (Zero Chipmunk / Zero High-Pitch!)
ADULT_VOICES = {
    # Adult Male Voices (Deep, Mature & Natural)
    "Kabir - Heavy Deep Bass Adult Male (Trailer)": {"category": "Male", "base": "hi-IN-MadhurNeural", "pitch": -18, "rate": -6},
    "Vikram - Mature Baritone Adult Male (Storyteller)": {"category": "Male", "base": "hi-IN-MadhurNeural", "pitch": -12, "rate": -4},
    "Arjun - Crisp Adult News Anchor Male": {"category": "Male", "base": "hi-IN-MadhurNeural", "pitch": -6, "rate": 0},
    "Aarav - Warm Radio RJ Adult Male": {"category": "Male", "base": "hi-IN-MadhurNeural", "pitch": -3, "rate": 2},
    "Rohan - Clear Indian Adult Male (YouTuber)": {"category": "Male", "base": "en-IN-PrabhatNeural", "pitch": -8, "rate": 0},
    "Dev - Serious Documentary Adult Male": {"category": "Male", "base": "en-IN-PrabhatNeural", "pitch": -14, "rate": -5},

    # Adult Female Voices (Mature, Warm & Natural)
    "Kavya - Deep Mature Adult Female (Storyteller)": {"category": "Female", "base": "hi-IN-SwaraNeural", "pitch": -10, "rate": -4},
    "Aarohi - Natural Clear Adult Female (Hindi)": {"category": "Female", "base": "hi-IN-SwaraNeural", "pitch": -4, "rate": 0},
    "Diya - Crisp News & Corporate Adult Female": {"category": "Female", "base": "hi-IN-SwaraNeural", "pitch": -2, "rate": 2},
    "Meera - Soft Emotional Adult Female": {"category": "Female", "base": "en-IN-NeerjaNeural", "pitch": -6, "rate": -3},
    "Ananya - Warm Presenter Adult Female": {"category": "Female", "base": "en-IN-NeerjaNeural", "pitch": -2, "rate": 0},

    # Kids Voices (Only when explicitly requested)
    "Chintu - Kid Boy (6 yrs)": {"category": "Kids", "base": "hi-IN-MadhurNeural", "pitch": 16, "rate": 4},
    "Chutki - Kid Girl (6 yrs)": {"category": "Kids", "base": "hi-IN-SwaraNeural", "pitch": 15, "rate": 4},
}

EXPRESSIONS = {
    "Neutral": {"pitch_mod": 0, "rate_mod": 0},
    "Serious / Deep": {"pitch_mod": -4, "rate_mod": -4},
    "Happy / Warm": {"pitch_mod": 0, "rate_mod": 4},
    "Energetic": {"pitch_mod": 0, "rate_mod": 7},
    "Sad / Emotional": {"pitch_mod": -3, "rate_mod": -6},
}

async def synthesize_clean_audio(text: str, voice_label: str, expression: str = "Neutral") -> str:
    v_cfg = ADULT_VOICES.get(voice_label, ADULT_VOICES["Aarohi - Natural Clear Adult Female (Hindi)"])
    exp_cfg = EXPRESSIONS.get(expression, {"pitch_mod": 0, "rate_mod": 0})
    final_pitch = v_cfg["pitch"] + exp_cfg["pitch_mod"]
    final_rate = v_cfg["rate"] + exp_cfg["rate_mod"]

    file_id = str(uuid.uuid4())[:8]
    raw_mp3 = os.path.join(AUDIO_DIR, f"raw_{file_id}.mp3")
    clean_mp3 = os.path.join(AUDIO_DIR, f"voice_{file_id}.mp3")

    communicate = edge_tts.Communicate(text, v_cfg["base"], rate=f"{final_rate:+d}%", pitch=f"{final_pitch:+d}Hz")
    await communicate.save(raw_mp3)

    # Rich Adult Bass & Clarity EQ (No sample rate or speed change!)
    af = "equalizer=f=150:width_type=h:width=100:g=4,equalizer=f=2800:width_type=h:width=900:g=2,loudnorm"
    cmd = ["ffmpeg", "-y", "-i", raw_mp3, "-af", af, "-b:a", "192k", clean_mp3]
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
    """List natural adult Hindi voices. Categories: 'Male', 'Female', 'Kids', or 'all'."""
    if category.lower() == "all":
        return list(ADULT_VOICES.keys())
    return [k for k, v in ADULT_VOICES.items() if category.lower() in v["category"].lower()]

@mcp.tool()
async def generate_hindi_voice(text: str, voice_name: str = "Kabir - Heavy Deep Bass Adult Male (Trailer)", expression: str = "Neutral") -> dict:
    """Generate natural adult Hindi voiceover with a 1-click direct download link."""
    host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    fname = await synthesize_clean_audio(text, voice_name, expression)
    return {
        "status": "success",
        "voice_used": voice_name,
        "one_click_download_mp3": f"https://{host}/dl/audio/{fname}"
    }

@mcp.tool()
async def auto_create_hindi_voice_video(text: str, voice_name: str = "Kabir - Heavy Deep Bass Adult Male (Trailer)", expression: str = "Neutral") -> dict:
    """Generate natural adult Hindi voiceover AND create a ready-to-download MP4 video."""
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
        "status": "LIVE & RUNNING (100% Adult Natural Edition)",
        "voices_available": list(ADULT_VOICES.keys()),
        "claude_mcp_url": f"https://{host}/mcp"
    }

app.mount("/", mcp_http)
