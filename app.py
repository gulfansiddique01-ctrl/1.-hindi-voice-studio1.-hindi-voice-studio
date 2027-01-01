import os, uuid, random, asyncio, base64, wave, contextlib, subprocess, urllib.request, urllib.error, urllib.parse, json, edge_tts
from fastapi import FastAPI, Body, Query
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from voices_db import VOICES, pick_voice, mount_studio

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR, VIDEO_DIR = os.path.join(BASE_DIR, "media", "audio"), os.path.join(BASE_DIR, "media", "videos")
os.makedirs(AUDIO_DIR, exist_ok=True); os.makedirs(VIDEO_DIR, exist_ok=True)
mcp = FastMCP("Gemini1000VoiceStudio", stateless_http=True, transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

def get_host() -> str:
    d = "one-hindi-voice-studio1-hindi-voice" + "." + "onrender.com"
    r = os.environ.get("RENDER_EXTERNAL_HOSTNAME", d).strip().replace("https://", "").replace("http://", "").rstrip("/")
    return r or d

def pcm_to_mp3(pcm: bytes, out_mp3: str):
    wav_f = out_mp3 + ".wav"
    with wave.open(wav_f, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000); wf.writeframes(pcm)
    subprocess.run(["ffmpeg", "-y", "-i", wav_f, "-b:a", "192k", out_mp3], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(wav_f): os.remove(wav_f)

def call_gemini(url: str, payload: dict, key: str) -> bytes:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return base64.b64decode(json.loads(resp.read().decode("utf-8"))["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])

async def make_audio(text: str, vname: str, style: str = "", strict: bool = False):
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
        payload = {"contents": [{"parts": [{"text": f"Perform this Hindi/Hinglish script like a real human voice actor with {act}. Put real life, emotion, and energy into every word:\n\n{text}"}]}], "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v["gemini"]}}}}}
        for attempt in range(3):
            try:
                pcm = await asyncio.to_thread(call_gemini, url, payload, key)
                pcm_to_mp3(pcm, out_mp3)
                if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 1000: return f"v_{fid}.mp3", f"Gemini 2.5 Native Human Engine ({v['gemini']})"
            except urllib.error.HTTPError as he:
                err = f"HTTP {he.code}"
                if he.code in (429, 500, 503) and attempt < 2: await asyncio.sleep(5 * (attempt + 1)); continue
                break
            except Exception as e:
                err = str(e)[:120]
                if attempt < 2: await asyncio.sleep(3); continue
                break
    if strict: raise RuntimeError(f"Gemini Engine stopped: {err}")
    await edge_tts.Communicate(text, v["edge"], rate="+4%", pitch="+0Hz").save(out_mp3)
    return f"v_{fid}.mp3", "Edge Backup Engine"

def make_video(afn: str) -> str:
    vid = f"vid_{uuid.uuid4().hex[:8]}.mp4"
    subprocess.run(["ffmpeg", "-y", "-i", os.path.join(AUDIO_DIR, afn), "-filter_complex", "[0:a]showwaves=s=1280x720:mode=cline:colors=0x38bdf8|0x818cf8:rate=30,format=yuv420p[v]", "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-b:a", "192k", os.path.join(VIDEO_DIR, vid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return vid

@mcp.tool()
def search_1000_voices(query: str = "", category: str = "all", limit: int = 100) -> dict:
    """Browse all 1,000 expressive Gemini Native Human Voices (350 Male, 350 Female, 150 Boy Kid, 150 Girl Kid)."""
    matches = [k for k, v in VOICES.items() if (category.lower() == "all" or category.lower() in v["cat"].lower()) and (not query or query.lower() in k.lower())]
    return {"total_studio_voices": 1000, "matching_count": len(matches), "voices": matches[:limit]}

@mcp.tool()
async def auto_cast_and_generate_voice(text: str, category: str = "Male", mood: str = "High-Energy YouTuber", create_video: bool = True) -> dict:
    """Auto-picks best matching voice from 1,000 voices and returns permanent self-healing MP3 + MP4 links."""
    cands = [k for k, v in VOICES.items() if category.lower() in v["cat"].lower() and mood.lower() in k.lower()] or [k for k, v in VOICES.items() if category.lower() in v["cat"].lower()]
    chosen = random.choice(cands) if cands else "Charlie #1 - Male [High-Energy YouTuber] (Puck)"
    h, s = get_host(), chr(47)
    fn, eng = await make_audio(text, chosen, "", True)
    qt, qv = urllib.parse.quote(text[:400]), urllib.parse.quote(chosen)
    res = {"status": "success", "engine_used": eng, "auto_selected_voice": chosen, "download_mp3": "https:" + s + s + h + s + "dl" + s + "audio" + s + fn + f"?text={qt}&voice={qv}"}
    if create_video: res["download_mp4"] = "https:" + s + s + h + s + "dl" + s + "videos" + s + make_video(fn) + f"?text={qt}&voice={qv}"
    return res

@mcp.tool()
async def generate_hindi_voice(text: str, voice_name: str = "Charlie #1 - Male [High-Energy YouTuber] (Puck)", style: str = "", strict_gemini: bool = True) -> dict:
    """Generate expressive real human Gemini voiceover from ANY of the 1,000 voices with permanent self-healing MP3 link."""
    h, (mname, _), s = get_host(), pick_voice(voice_name), chr(47)
    fn, eng = await make_audio(text, mname, style, strict_gemini)
    qt, qv = urllib.parse.quote(text[:400]), urllib.parse.quote(mname)
    return {"status": "success", "engine_used": eng, "voice": mname, "download_mp3": "https:" + s + s + h + s + "dl" + s + "audio" + s + fn + f"?text={qt}&voice={qv}"}

@mcp.tool()
async def auto_create_hindi_voice_video(text: str, voice_name: str = "Charlie #1 - Male [High-Energy YouTuber] (Puck)", style: str = "", strict_gemini: bool = True) -> dict:
    """Generate expressive real human Gemini voiceover AND MP4 video with permanent self-healing download links."""
    h, (mname, _), s = get_host(), pick_voice(voice_name), chr(47)
    afn, eng = await make_audio(text, mname, style, strict_gemini)
    qt, qv = urllib.parse.quote(text[:400]), urllib.parse.quote(mname)
    return {"status": "success", "engine_used": eng, "voice": mname, "download_mp3": "https:" + s + s + h + s + "dl" + s + "audio" + s + afn + f"?text={qt}&voice={qv}", "download_mp4": "https:" + s + s + h + s + "dl" + s + "videos" + s + make_video(afn) + f"?text={qt}&voice={qv}"}

@mcp.tool()
async def create_multi_character_dialogue(script_lines: list[dict], create_video: bool = True) -> dict:
    """Create a multi-character Hindi podcast/story from [{'voice': 'Charlie', 'text': '...'}], merge into 1 MP3 + MP4."""
    h, s, parts, engines = get_host(), chr(47), [], []
    for item in script_lines:
        fn, eng = await make_audio(item.get("text", ""), item.get("voice", "Charlie"), "", True)
        parts.append(os.path.join(AUDIO_DIR, fn)); engines.append(eng)
    mid, lst_f = f"mix_{uuid.uuid4().hex[:8]}.mp3", os.path.join(AUDIO_DIR, f"lst_{uuid.uuid4().hex[:8]}.txt")
    with open(lst_f, "w", encoding="utf-8") as f:
        for p in parts: f.write(f"file '{p}'\n")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst_f, "-c", "copy", os.path.join(AUDIO_DIR, mid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(lst_f): os.remove(lst_f)
    res = {"status": "success", "engines": engines, "download_mp3": "https:" + s + s + h + s + "dl" + s + "audio" + s + mid}
    if create_video: res["download_mp4"] = "https:" + s + s + h + s + "dl" + s + "videos" + s + make_video(mid)
    return res

mcp_http = mcp.streamable_http_app()
@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run(): yield

app = FastAPI(title="Gemini 1000 Native Human Voice & Video Studio", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], expose_headers=["Mcp-Session-Id"])
def home(): return {"status": "LIVE - 1000 GEMINI VOICES + MULTI-DIALOGUE + SELF-HEALING v10", "gemini_engine_active": bool(os.environ.get("GEMINI_API_KEY", "").strip()), "total_voices": len(VOICES)}
async def dl(folder: str, filename: str, text: str = Query(default=""), voice: str = Query(default="Charlie")):
    fpath = os.path.join(BASE_DIR, "media", folder, filename)
    if not os.path.exists(fpath) and text:
        afn, _ = await make_audio(text, voice, "", False)
        fpath = os.path.join(AUDIO_DIR, afn) if folder == "audio" else os.path.join(VIDEO_DIR, make_video(afn))
    return FileResponse(path=fpath, filename=filename, media_type="application/octet-stream") if os.path.exists(fpath) else {"error": "File expired."}
async def api_tts(data: dict = Body(...)):
    txt, vname = data.get("text", "Namaste"), data.get("voice", "Charlie")
    h, (mname, _), s = get_host(), pick_voice(vname), chr(47)
    fn, eng = await make_audio(txt, mname, "", False)
    qt, qv = urllib.parse.quote(txt[:400]), urllib.parse.quote(mname)
    return {"status": "success", "engine": eng, "voice": mname, "audio_url": "https:" + s + s + h + s + "dl" + s + "audio" + s + fn + f"?text={qt}&voice={qv}"}
mount_studio(app, mcp_http, home, api_tts, dl, BASE_DIR)
