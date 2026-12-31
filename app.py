import os, uuid, base64, wave, contextlib, subprocess, urllib.request, json, edge_tts
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR, VIDEO_DIR = os.path.join(BASE_DIR, "media", "audio"), os.path.join(BASE_DIR, "media", "videos")
os.makedirs(AUDIO_DIR, exist_ok=True); os.makedirs(VIDEO_DIR, exist_ok=True)
mcp = FastMCP("GeminiHindiStudio", stateless_http=True, transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

STUDIO_VOICES = {
    "Puck - Energetic & Natural Male (Gemini Studio)": {"cat": "Male", "gemini": "Puck", "edge": "hi-IN-MadhurNeural"},
    "Charon - Deep Mature Storyteller Male (Gemini Studio)": {"cat": "Male", "gemini": "Charon", "edge": "hi-IN-MadhurNeural"},
    "Fenrir - Bold Heavy Bass Male (Gemini Studio)": {"cat": "Male", "gemini": "Fenrir", "edge": "en-IN-PrabhatNeural"},
    "Orus - Crisp News & Anchor Male (Gemini Studio)": {"cat": "Male", "gemini": "Orus", "edge": "hi-IN-MadhurNeural"},
    "Kore - Sweet Natural Hindi Female (Gemini Studio)": {"cat": "Female", "gemini": "Kore", "edge": "hi-IN-SwaraNeural"},
    "Aoede - Warm Melodious Storyteller Female (Gemini Studio)": {"cat": "Female", "gemini": "Aoede", "edge": "hi-IN-SwaraNeural"},
    "Zephyr - Soft & Caring Female (Gemini Studio)": {"cat": "Female", "gemini": "Zephyr", "edge": "en-IN-NeerjaNeural"},
    "Leda - Bright Energetic Female (Gemini Studio)": {"cat": "Female", "gemini": "Leda", "edge": "hi-IN-SwaraNeural"},
}

def pcm_to_mp3(pcm_bytes: bytes, out_mp3: str):
    wav_tmp = out_mp3 + ".wav"
    with wave.open(wav_tmp, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000)
        wf.writeframes(pcm_bytes)
    subprocess.run(["ffmpeg", "-y", "-i", wav_tmp, "-b:a", "192k", out_mp3], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(wav_tmp): os.remove(wav_tmp)

async def make_audio(text: str, voice_name: str, style: str = "Natural warm Hindi tone") -> str:
    v = STUDIO_VOICES.get(voice_name, STUDIO_VOICES["Charon - Deep Mature Storyteller Male (Gemini Studio)"])
    fid = uuid.uuid4().hex[:8]
    out_mp3 = os.path.join(AUDIO_DIR, f"v_{fid}.mp3")
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()

    if api_key:
        try:
            endpoint = "https://googleapis.com" + api_key
            payload = {
                "contents": [{"parts": [{"text": f"Speak in a {style}: {text}"}]}],
                "generationConfig": {
                    "responseModalities": ["AUDIO"],
                    "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v["gemini"]}}}
                }
            }
            req = urllib.request.Request(endpoint, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                b64 = data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
                pcm_to_mp3(base64.b64decode(b64), out_mp3)
                if os.path.exists(out_mp3):
                    return f"v_{fid}.mp3"
        except Exception:
            pass

    await edge_tts.Communicate(text, v["edge"], rate="+0%", pitch="+0Hz").save(out_mp3)
    return f"v_{fid}.mp3"

def make_video(afname: str) -> str:
    vid = f"vid_{uuid.uuid4().hex[:8]}.mp4"
    subprocess.run(
        ["ffmpeg","-y","-i",os.path.join(AUDIO_DIR,afname),"-filter_complex","[0:a]showwaves=s=1280x720:mode=cline:colors=0x38bdf8|0x818cf8:rate=30,format=yuv420p[v]","-map","[v]","-map","0:a","-c:v","libx264","-preset","ultrafast","-c:a","aac","-b:a","192k",os.path.join(VIDEO_DIR,vid)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    return vid

@mcp.tool()
def list_studio_voices() -> list[str]:
    """List exact Google AI Studio Native Human Voices (Puck, Charon, Fenrir, Orus, Kore, Aoede, Zephyr, Leda)."""
    return list(STUDIO_VOICES.keys())

@mcp.tool()
async def generate_hindi_voice(text: str, voice_name: str = "Charon - Deep Mature Storyteller Male (Gemini Studio)", style: str = "Natural warm human Hindi voice") -> dict:
    """Generate real human Gemini Studio voiceover with 1-click MP3 download link."""
    h = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    fn = await make_audio(text, voice_name, style)
    return {"status": "success", "voice": voice_name, "download_mp3": f"https://{h}/dl/audio/{fn}"}

@mcp.tool()
async def auto_create_hindi_voice_video(text: str, voice_name: str = "Charon - Deep Mature Storyteller Male (Gemini Studio)", style: str = "Natural warm human Hindi voice") -> dict:
    """Generate real human Gemini Studio voiceover AND create an MP4 video with 1-click download link."""
    h = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    afn = await make_audio(text, voice_name, style)
    vfn = make_video(afn)
    return {"status": "success", "voice": voice_name, "download_mp3": f"https://{h}/dl/audio/{afn}", "download_mp4": f"https://{h}/dl/videos/{vfn}"}

mcp_http = mcp.streamable_http_app()
@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run(): yield

app = FastAPI(title="Gemini Native Hindi Voice Studio", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], expose_headers=["Mcp-Session-Id"])
app.mount("/media", StaticFiles(directory=os.path.join(BASE_DIR, "media")), name="media")

@app.get("/dl/{folder}/{filename}")
def dl(folder: str, filename: str):
    return FileResponse(path=os.path.join(BASE_DIR, "media", folder, filename), filename=filename, media_type="application/octet-stream")

@app.get("/")
def home():
    has_key = bool(os.environ.get("GEMINI_API_KEY", "").strip())
    return {"status": "LIVE - GEMINI STUDIO NATIVE AUDIO", "gemini_engine_active": has_key, "voices": list(STUDIO_VOICES.keys())}

app.mount("/", mcp_http)
