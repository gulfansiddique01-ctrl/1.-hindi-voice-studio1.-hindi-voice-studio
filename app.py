import os, uuid, random, asyncio, contextlib, urllib.parse
from fastapi import FastAPI, Body, Query
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from voices_db import VOICES, pick_voice, mount_studio
from audio_engine import BASE_DIR, AUDIO_DIR, VIDEO_DIR, get_host, make_audio, make_video, concat_mp3

mcp = FastMCP("Gemini1000VoiceStudio", stateless_http=True, transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

@mcp.tool()
def search_1000_voices(query: str = "", category: str = "all", limit: int = 100) -> dict:
    """Browse all 1,000 expressive Gemini Native Human Voices (350 Male, 350 Female, 150 Boy Kid, 150 Girl Kid)."""
    matches = [k for k, v in VOICES.items() if (category.lower() == "all" or category.lower() in v["cat"].lower()) and (not query or query.lower() in k.lower())]
    return {"total_studio_voices": 1000, "matching_count": len(matches), "voices": matches[:limit]}

@mcp.tool()
async def auto_cast_and_generate_voice(text: str, category: str = "Male", mood: str = "High-Energy YouTuber", create_video: bool = True) -> dict:
    """Auto-picks best matching voice from 1,000 voices, splits long scripts so ZERO words cut off, and returns MP3 + MP4 links."""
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
    """Generate full uncut Hindi voiceover (auto-chunks long paragraphs) with permanent MP3 download link."""
    h, (mname, _), s = get_host(), pick_voice(voice_name), chr(47)
    fn, eng = await make_audio(text, mname, style, strict_gemini)
    qt, qv = urllib.parse.quote(text[:400]), urllib.parse.quote(mname)
    return {"status": "success", "engine_used": eng, "voice": mname, "download_mp3": "https:" + s + s + h + s + "dl" + s + "audio" + s + fn + f"?text={qt}&voice={qv}"}

@mcp.tool()
async def auto_create_hindi_voice_video(text: str, voice_name: str = "Charlie #1 - Male [High-Energy YouTuber] (Puck)", style: str = "", strict_gemini: bool = True) -> dict:
    """Generate full uncut Hindi voiceover AND MP4 video with permanent self-healing download links."""
    h, (mname, _), s = get_host(), pick_voice(voice_name), chr(47)
    afn, eng = await make_audio(text, mname, style, strict_gemini)
    qt, qv = urllib.parse.quote(text[:400]), urllib.parse.quote(mname)
    return {"status": "success", "engine_used": eng, "voice": mname, "download_mp3": "https:" + s + s + h + s + "dl" + s + "audio" + s + afn + f"?text={qt}&voice={qv}", "download_mp4": "https:" + s + s + h + s + "dl" + s + "videos" + s + make_video(afn) + f"?text={qt}&voice={qv}"}

@mcp.tool()
async def create_multi_character_dialogue(script_lines: list[dict], create_video: bool = True) -> dict:
    """Create a full uncut multi-character Hindi story/podcast from [{'voice': 'Charlie', 'text': '...'}], merge into 1 MP3 + MP4."""
    h, s, parts, engines = get_host(), chr(47), [], []
    for idx, item in enumerate(script_lines):
        if idx > 0: await asyncio.sleep(3.5)
        fn, eng = await make_audio(item.get("text", ""), item.get("voice", "Charlie"), "", True)
        parts.append(os.path.join(AUDIO_DIR, fn)); engines.append(eng)
    mid = f"mix_{uuid.uuid4().hex[:8]}.mp3"
    concat_mp3(parts, os.path.join(AUDIO_DIR, mid))
    res = {"status": "success", "engines": engines, "download_mp3": "https:" + s + s + h + s + "dl" + s + "audio" + s + mid}
    if create_video: res["download_mp4"] = "https:" + s + s + h + s + "dl" + s + "videos" + s + make_video(mid)
    return res

mcp_http = mcp.streamable_http_app()
@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run(): yield

app = FastAPI(title="Gemini 1000 Native Human Voice & Video Studio", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], expose_headers=["Mcp-Session-Id"])
def home(): return {"status": "LIVE - SMART CHUNKER + 1000 VOICES + ZERO CUTOFF v11", "gemini_engine_active": bool(os.environ.get("GEMINI_API_KEY", "").strip()), "total_voices": len(VOICES)}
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
