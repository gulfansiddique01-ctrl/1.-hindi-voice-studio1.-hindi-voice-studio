import os, uuid, asyncio, base64, wave, contextlib, subprocess, urllib.request, urllib.error, json, edge_tts
from fastapi import FastAPI, Body
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR, VIDEO_DIR = os.path.join(BASE_DIR, "media", "audio"), os.path.join(BASE_DIR, "media", "videos")
os.makedirs(AUDIO_DIR, exist_ok=True); os.makedirs(VIDEO_DIR, exist_ok=True)
mcp = FastMCP("GeminiHindiStudio", stateless_http=True, transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

VOICES = {
    "Charlie - High-Energy Youthful Male (Puck)": {"gemini": "Puck", "acting": "high-energy, enthusiastic, lively, expressive young Indian YouTuber tone with natural pauses", "edge": "hi-IN-MadhurNeural"},
    "Adam - Deep Heavy Bass Male (Fenrir)": {"gemini": "Fenrir", "acting": "deep, powerful, dramatic, inspiring cinematic trailer voice with strong emotion", "edge": "en-IN-PrabhatNeural"},
    "James - Mature Warm Storyteller Male (Charon)": {"gemini": "Charon", "acting": "deep, warm, soulful, emotional storyteller voice with natural human breath", "edge": "hi-IN-MadhurNeural"},
    "Liam - Crisp News & Explainer Male (Orus)": {"gemini": "Orus", "acting": "clear, confident, engaging, conversational presenter voice", "edge": "hi-IN-MadhurNeural"},
    "Rachel - Sweet & Lively Hindi Female (Kore)": {"gemini": "Kore", "acting": "warm, expressive, lively, natural Indian female voice with genuine emotion", "edge": "hi-IN-SwaraNeural"},
    "Bella - Warm Emotional Storyteller Female (Aoede)": {"gemini": "Aoede", "acting": "soulful, heartfelt, expressive storyteller female voice", "edge": "hi-IN-SwaraNeural"},
    "Domi - Energetic Reel & Shorts Female (Leda)": {"gemini": "Leda", "acting": "super energetic, upbeat, exciting young female creator tone", "edge": "hi-IN-SwaraNeural"},
    "Elli - Soft & Caring Female (Zephyr)": {"gemini": "Zephyr", "acting": "gentle, warm, caring, natural human voice", "edge": "en-IN-NeerjaNeural"},
}

def pick_voice(name: str):
    if name in VOICES: return name, VOICES[name]
    q = name.lower().strip()
    for k, v in VOICES.items():
        if q and q.split()[0] in k.lower(): return k, v
    return "Charlie - High-Energy Youthful Male (Puck)", VOICES["Charlie - High-Energy Youthful Male (Puck)"]

def get_host() -> str:
    d = "one-hindi-voice-studio1-hindi-voice" + "." + "onrender.com"
    r = os.environ.get("RENDER_EXTERNAL_HOSTNAME", d).strip().replace("https://", "").replace("http://", "").rstrip("/")
    return r if r else d

def pcm_to_mp3(pcm: bytes, out_mp3: str):
    wav_f = out_mp3 + ".wav"
    with wave.open(wav_f, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000); wf.writeframes(pcm)
    subprocess.run(["ffmpeg", "-y", "-i", wav_f, "-b:a", "192k", out_mp3], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(wav_f): os.remove(wav_f)

def call_gemini(url: str, payload: dict, key: str) -> bytes:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=45) as resp:
        d = json.loads(resp.read().decode("utf-8"))
        return base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])

async def make_audio(text: str, vname: str, style: str = "", strict: bool = True):
    mname, v = pick_voice(vname)
    fid = uuid.uuid4().hex[:8]
    out_mp3 = os.path.join(AUDIO_DIR, f"v_{fid}.mp3")
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    act = style if style else v["acting"]
    err = "none"
    if key:
        s = chr(47)
        g_host = "generativelanguage" + "." + "googleapis.com"
        g_path = s + "v1beta" + s + "models" + s + "gemini-2.5-flash-preview-tts:generateContent"
        url = "https:" + s + s + g_host + g_path + "?key=" + key
        prompt = f"Perform this Hindi/Hinglish script like a real human voice actor with {act}. Put real life, emotion, and energy into every word:\n\n{text}"
        payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v["gemini"]}}}}}
        for attempt in range(3):
            try:
                pcm = await asyncio.to_thread(call_gemini, url, payload, key)
                pcm_to_mp3(pcm, out_mp3)
                if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 1000:
                    return f"v_{fid}.mp3", f"Gemini 2.5 Native Human Engine ({v['gemini']})"
            except urllib.error.HTTPError as he:
                err = f"HTTP {he.code}: {he.read().decode('utf-8', errors='ignore')[:150]}"
                if he.code in (429, 500, 503) and attempt < 2:
                    await asyncio.sleep(5 * (attempt + 1)); continue
                break
            except Exception as e:
                err = str(e)[:150]
                if attempt < 2:
                    await asyncio.sleep(3); continue
                break
    else:
        err = "GEMINI_API_KEY missing in Render Environment"
    if strict:
        raise RuntimeError(f"Gemini Engine stopped (strict mode prevented voice switching). Reason: {err}")
    await edge_tts.Communicate(text, v["edge"], rate="+4%", pitch="+0Hz").save(out_mp3)
    return f"v_{fid}.mp3", "Edge Backup Engine"

def make_video(afn: str) -> str:
    vid = f"vid_{uuid.uuid4().hex[:8]}.mp4"
    subprocess.run(["ffmpeg", "-y", "-i", os.path.join(AUDIO_DIR, afn), "-filter_complex", "[0:a]showwaves=s=1280x720:mode=cline:colors=0x38bdf8|0x818cf8:rate=30,format=yuv420p[v]", "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-b:a", "192k", os.path.join(VIDEO_DIR, vid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return vid

@mcp.tool()
def list_studio_voices() -> list[str]:
    """List the 8 pure Gemini Studio Native Human Voices: Charlie (Puck), Adam (Fenrir), James (Charon), Liam (Orus), Rachel (Kore), Bella (Aoede), Domi (Leda), Elli (Zephyr)."""
    return list(VOICES.keys())

@mcp.tool()
async def generate_hindi_voice(text: str, voice_name: str = "Charlie - High-Energy Youthful Male (Puck)", style: str = "", strict_gemini: bool = True) -> dict:
    """Generate expressive real human Gemini Studio voiceover with auto-retry and strict engine lock."""
    h, (mname, _), s = get_host(), pick_voice(voice_name), chr(47)
    fn, eng = await make_audio(text, mname, style, strict_gemini)
    return {"status": "success", "engine_used": eng, "voice": mname, "download_mp3": "https:" + s + s + h + s + "dl" + s + "audio" + s + fn}

@mcp.tool()
async def auto_create_hindi_voice_video(text: str, voice_name: str = "Charlie - High-Energy Youthful Male (Puck)", style: str = "", strict_gemini: bool = True) -> dict:
    """Generate expressive real human Gemini Studio voiceover AND create an MP4 video with strict engine lock."""
    h, (mname, _), s = get_host(), pick_voice(voice_name), chr(47)
    afn, eng = await make_audio(text, mname, style, strict_gemini)
    vfn = make_video(afn)
    return {"status": "success", "engine_used": eng, "voice": mname, "download_mp3": "https:" + s + s + h + s + "dl" + s + "audio" + s + afn, "download_mp4": "https:" + s + s + h + s + "dl" + s + "videos" + s + vfn}

mcp_http = mcp.streamable_http_app()
@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run(): yield

app = FastAPI(title="Gemini Expressive Hindi Voice Studio", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], expose_headers=["Mcp-Session-Id"])

def home():
    return {"status": "LIVE - WEB APP + MCP STUDIO v6", "gemini_engine_active": bool(os.environ.get("GEMINI_API_KEY", "").strip()), "voices": list(VOICES.keys())}

def dl(folder: str, filename: str):
    return FileResponse(path=os.path.join(BASE_DIR, "media", folder, filename), filename=filename, media_type="application/octet-stream")

async def api_tts(data: dict = Body(...)):
    txt = data.get("text", "Namaste")
    vname = data.get("voice", "Charlie")
    h, (mname, _), s = get_host(), pick_voice(vname), chr(47)
    fn, eng = await make_audio(txt, mname, "", False)
    return {"status": "success", "engine": eng, "voice": mname, "audio_url": "https:" + s + s + h + s + "media" + s + "audio" + s + fn}

s = chr(47)
app.add_api_route(s, home, methods=["GET"])
app.add_api_route(s + "api" + s + "tts", api_tts, methods=["POST"])
app.add_api_route(s + "dl" + s + "{folder}" + s + "{filename}", dl, methods=["GET"])
app.mount(s + "media", StaticFiles(directory=os.path.join(BASE_DIR, "media")), name="media")
app.mount(s, mcp_http)
