import os
import uuid
import base64
import wave
import contextlib
import subprocess
import urllib.request
import urllib.error
import json
import edge_tts
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR = os.path.join(BASE_DIR, "media", "audio")
VIDEO_DIR = os.path.join(BASE_DIR, "media", "videos")
os.makedirs(AUDIO_DIR, exist_ok=True)
os.makedirs(VIDEO_DIR, exist_ok=True)

mcp = FastMCP(
    "GeminiHindiStudio",
    stateless_http=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False)
)

STUDIO_VOICES = {
    "Charlie - High-Energy Youthful Male (Full Jaan & Josh)": {
        "cat": "Male",
        "gemini": "Puck",
        "acting": "high-energy, enthusiastic, lively, expressive young Indian YouTuber tone with natural pauses and excitement",
        "edge": "hi-IN-MadhurNeural"
    },
    "Adam - Deep Heavy Bass Male (Trailer & Motivational)": {
        "cat": "Male",
        "gemini": "Fenrir",
        "acting": "deep, powerful, dramatic, inspiring cinematic trailer voice with strong emotion",
        "edge": "en-IN-PrabhatNeural"
    },
    "James - Mature Warm Storyteller Male": {
        "cat": "Male",
        "gemini": "Charon",
        "acting": "deep, warm, soulful, emotional storyteller voice with natural human breath and pauses",
        "edge": "hi-IN-MadhurNeural"
    },
    "Liam - Crisp News & Explainer Male": {
        "cat": "Male",
        "gemini": "Orus",
        "acting": "clear, confident, engaging, conversational presenter voice",
        "edge": "hi-IN-MadhurNeural"
    },
    "Rachel - Sweet & Lively Hindi Female": {
        "cat": "Female",
        "gemini": "Kore",
        "acting": "warm, expressive, lively, natural Indian female voice with genuine emotion",
        "edge": "hi-IN-SwaraNeural"
    },
    "Bella - Warm Emotional Storyteller Female": {
        "cat": "Female",
        "gemini": "Aoede",
        "acting": "soulful, heartfelt, expressive storyteller female voice",
        "edge": "hi-IN-SwaraNeural"
    },
    "Domi - Energetic Reel & Shorts Female": {
        "cat": "Female",
        "gemini": "Leda",
        "acting": "super energetic, upbeat, exciting young female creator tone",
        "edge": "hi-IN-SwaraNeural"
    },
    "Elli - Soft & Caring Female": {
        "cat": "Female",
        "gemini": "Zephyr",
        "acting": "gentle, warm, caring, natural human voice",
        "edge": "en-IN-NeerjaNeural"
    },
}

def resolve_voice(voice_name: str) -> tuple[str, dict]:
    if voice_name in STUDIO_VOICES:
        return voice_name, STUDIO_VOICES[voice_name]
    q = voice_name.lower().strip()
    for k, v in STUDIO_VOICES.items():
        if q and q.split()[0] in k.lower():
            return k, v
    default_k = "Charlie - High-Energy Youthful Male (Full Jaan & Josh)"
    return default_k, STUDIO_VOICES[default_k]

def get_public_host() -> str:
    default_host = "one-hindi-voice-studio1-hindi-voice" + "." + "onrender.com"
    raw = os.environ.get("RENDER_EXTERNAL_HOSTNAME", default_host).strip()
    raw = raw.replace("https://", "").replace("http://", "").rstrip("/")
    return raw if raw else default_host

def pcm_to_mp3(pcm_bytes: bytes, out_mp3: str):
    wav_tmp = out_mp3 + ".wav"
    with wave.open(wav_tmp, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(pcm_bytes)
    subprocess.run(
        ["ffmpeg", "-y", "-i", wav_tmp, "-b:a", "192k", out_mp3],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    if os.path.exists(wav_tmp):
        os.remove(wav_tmp)

async def make_audio(text: str, voice_name: str, style: str = "") -> tuple[str, str, str]:
    matched_name, v = resolve_voice(voice_name)
    fid = uuid.uuid4().hex[:8]
    out_mp3 = os.path.join(AUDIO_DIR, f"v_{fid}.mp3")
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    acting_dir = style if style else v["acting"]
    err_msg = "none"

    if api_key:
        try:
            api_host = "generativelanguage" + "." + "googleapis.com"
            api_path = "/v1beta/models/gemini-2.5-flash-preview-tts:generateContent"
            endpoint = "https://" + api_host + api_path + "?key=" + api_key
            prompt_text = (
                f"Perform this Hindi/Hinglish script like a real human voice actor with {acting_dir}. "
                f"Do NOT sound robotic or flat—put real life, emotion, and energy into every word:\n\n{text}"
            )
            payload = {
                "contents": [{"parts": [{"text": prompt_text}]}],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {
                        "voiceConfig": {
                            "prebuiltVoiceConfig": {"voiceName": v["gemini"]}
                        }
                    }
                }
            }
            req = urllib.request.Request(
                endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key}
            )
            with urllib.request.urlopen(req, timeout=40) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                b64 = data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
                pcm_to_mp3(base64.b64decode(b64), out_mp3)
                if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 1000:
                    return f"v_{fid}.mp3", f"Gemini 2.5 Native Human Engine ({v['gemini']})", "none"
        except urllib.error.HTTPError as he:
            err_msg = f"HTTP {he.code}: {he.read().decode('utf-8', errors='ignore')[:200]}"
        except Exception as e:
            err_msg = str(e)[:200]
    else:
        err_msg = "GEMINI_API_KEY is missing in Render Environment"

    await edge_tts.Communicate(text, v["edge"], rate="+4%", pitch="+0Hz").save(out_mp3)
    return f"v_{fid}.mp3", "Edge Backup Engine", err_msg

def make_video(afname: str) -> str:
    vid = f"vid_{uuid.uuid4().hex[:8]}.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", os.path.join(AUDIO_DIR, afname),
            "-filter_complex", "[0:a]showwaves=s=1280x720:mode=cline:colors=0x38bdf8|0x818cf8:rate=30,format=yuv420p[v]",
            "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "ultrafast",
            "-c:a", "aac", "-b:a", "192k", os.path.join(VIDEO_DIR, vid)
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    return vid

@mcp.tool()
def list_studio_voices() -> list[str]:
    """List expressive Google AI Studio Native Human Voices including Charlie (Puck), Adam (Fenrir), James (Charon), Rachel (Kore), Bella (Aoede), Domi (Leda)."""
    return list(STUDIO_VOICES.keys())

@mcp.tool()
async def generate_hindi_voice(text: str, voice_name: str = "Charlie - High-Energy Youthful Male (Full Jaan & Josh)", style: str = "") -> dict:
    """Generate expressive real human Gemini Studio voiceover (Charlie = Puck) with 1-click MP3 download link."""
    h = get_public_host()
    matched_name, _ = resolve_voice(voice_name)
    fn, engine, err = await make_audio(text, matched_name, style)
    return {
        "status": "success",
        "engine_used": engine,
        "voice": matched_name,
        "download_mp3": f"https://{h}/dl/audio/{fn}",
        "debug_info": err
    }

@mcp.tool()
async def auto_create_hindi_voice_video(text: str, voice_name: str = "Charlie - High-Energy Youthful Male (Full Jaan & Josh)", style: str = "") -> dict:
    """Generate expressive real human Gemini Studio voiceover AND create an MP4 video with 1-click download link."""
    h = get_public_host()
    matched_name, _ = resolve_voice(voice_name)
    afn, engine, err = await make_audio(text, matched_name, style)
    vfn = make_video(afn)
    return {
        "status": "success",
        "engine_used": engine,
        "voice": matched_name,
        "download_mp3": f"https://{h}/dl/audio/{afn}",
        "download_mp4": f"https://{h}/dl/videos/{vfn}",
        "debug_info": err
    }

mcp_http = mcp.streamable_http_app()

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield

app = FastAPI(title="Gemini Expressive Hindi Voice Studio", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"]
)

app.mount("/media", StaticFiles(directory=os.path.join(BASE_DIR, "media")), name="media")

@app.get("/dl/{folder}/{filename}")
def dl(folder: str, filename: str):
    return FileResponse(path=os.path.join(BASE_DIR, "media", folder, filename), filename=filename, media_type="application/octet-stream")

@app.get("/")
def home():
    has_key = bool(os.environ.get("GEMINI_API_KEY", "").strip())
    return {
        "status": "LIVE - VERIFIED CHARLIE EDITION v4",
        "gemini_engine_active": has_key,
        "voices": list(STUDIO_VOICES.keys())
    }

app.mount("/", mcp_http)
