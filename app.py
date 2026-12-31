import os, uuid, random, contextlib, subprocess, edge_tts
from fastapi import FastAPI, Form, UploadFile, File
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR, VIDEO_DIR = os.path.join(BASE_DIR, "media", "audio"), os.path.join(BASE_DIR, "media", "videos")
os.makedirs(AUDIO_DIR, exist_ok=True); os.makedirs(VIDEO_DIR, exist_ok=True)
mcp = FastMCP("HindiStudio1000", stateless_http=True, transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

# Priority Natural Indian & Multilingual Actors
M_BASES = ["hi-IN-MadhurNeural","en-IN-PrabhatNeural","en-US-AndrewMultilingualNeural","en-US-BrianMultilingualNeural","en-GB-RyanNeural","en-AU-WilliamNeural","en-CA-LiamNeural","de-DE-FlorianMultilingualNeural"]
F_BASES = ["hi-IN-SwaraNeural","en-IN-NeerjaNeural","en-US-AvaMultilingualNeural","en-US-EmmaMultilingualNeural","en-GB-SoniaNeural","en-AU-NatashaNeural","en-CA-ClaraNeural","fr-FR-VivienneMultilingualNeural","de-DE-SeraphinaMultilingualNeural","it-IT-IsabellaNeural"]
STYLES = ["Deep Trailer","Smooth RJ","Storyteller","News Anchor","Energetic","Calm","Emotional","Documentary","Tech","Casual"]
M_NAMES = ["Adam","James","Brian","Charlie","Liam","Marcus","Madhur","Kabir","Vikram","Aarav","Rohan","Arjun","Dev","Siddharth","Aditya","Karan","Varun","Nikhil","Harsh","Yash","Pranav","Abhishek","Kartik","Mayank","Tushar","Sumit","Amit","Mohit","Sahil","Kunal","Tarun","Rishi","Om","Shiv","Krishna"]
F_NAMES = ["Rachel","Bella","Domi","Elli","Charlotte","Swara","Neerja","Aarohi","Kavya","Ananya","Meera","Diya","Riya","Nandini","Tara","Priya","Neha","Sneha","Pooja","Isha","Tanvi","Shreya","Aditi","Kriti","Nisha","Swati","Anjali","Divya","Sonia","Komal","Simran","Trisha","Manya","Vani","Kiara"]
B_NAMES = ["Chintu","Aarush","Kanha","Vivaan","Reyansh","Bunty","Rudra","Ishaan","Atharv","Advik","Shaurya","Ayaan","Dhruv","Krish","Arnav"]
G_NAMES = ["Chutki","Pihu","Pari","Munni","Gudiya","Myra","Shanaya","Aanya","Navya","Saanvi","Aadhya","Anvi","Prisha","Ira","Mishka"]

VOICES = {}
for idx in range(350):
    n, st, b = M_NAMES[idx % len(M_NAMES)], STYLES[idx % len(STYLES)], M_BASES[idx % len(M_BASES)]
    VOICES[f"{n} #{idx+1} - Male ({st})"] = {"cat": "Male", "style": st, "base": b, "pitch": -12 + (idx % 12), "rate": -4 + (idx % 9)}
for idx in range(350):
    n, st, b = F_NAMES[idx % len(F_NAMES)], STYLES[idx % len(STYLES)], F_BASES[idx % len(F_BASES)]
    VOICES[f"{n} #{idx+1} - Female ({st})"] = {"cat": "Female", "style": st, "base": b, "pitch": -6 + (idx % 10), "rate": -4 + (idx % 9)}
for idx in range(150):
    n, b = B_NAMES[idx % len(B_NAMES)], M_BASES[idx % 2]
    VOICES[f"{n} #{idx+1} - Boy Kid"] = {"cat": "Boy Kid", "style": "Kid", "base": b, "pitch": 15 + (idx % 7), "rate": 2 + (idx % 6)}
for idx in range(150):
    n, b = G_NAMES[idx % len(G_NAMES)], F_BASES[idx % 2]
    VOICES[f"{n} #{idx+1} - Girl Kid"] = {"cat": "Girl Kid", "style": "Kid", "base": b, "pitch": 14 + (idx % 7), "rate": 2 + (idx % 6)}

EXP = {"Neutral": (0,0), "Happy": (2,4), "Excited": (4,7), "Sad": (-4,-6), "Angry": (2,6), "Whisper": (-3,-7)}

def pick_best_natural_voice(gender: str = "Male", mood: str = "Storyteller") -> str:
    # Prefer ultra-clear natural Indian/Multilingual models with balanced pitch
    preferred_bases = {"hi-IN-MadhurNeural", "hi-IN-SwaraNeural", "en-IN-PrabhatNeural", "en-IN-NeerjaNeural", "en-US-AndrewMultilingualNeural", "en-US-AvaMultilingualNeural"}
    candidates = [
        k for k, v in VOICES.items()
        if gender.lower() in v["cat"].lower()
        and v["base"] in preferred_bases
        and -8 <= v["pitch"] <= 4
        and (mood.lower() in v["style"].lower() or mood.lower() == "any")
    ]
    if not candidates:
        candidates = [k for k, v in VOICES.items() if gender.lower() in v["cat"].lower() and v["base"] in preferred_bases]
    return random.choice(candidates) if candidates else "Madhur #7 - Male (Emotional)"

async def make_audio(text: str, voice: str, exp: str = "Neutral", erate: int = 0, epitch: int = 0) -> str:
    v = VOICES.get(voice, VOICES["Madhur #7 - Male (Emotional)"])
    ep, er = EXP.get(exp, (0,0))
    fid = uuid.uuid4().hex[:8]
    raw, out = os.path.join(AUDIO_DIR, f"r_{fid}.mp3"), os.path.join(AUDIO_DIR, f"v_{fid}.mp3")
    await edge_tts.Communicate(text, v["base"], rate=f"{v['rate']+er+erate:+d}%", pitch=f"{v['pitch']+ep+epitch:+d}Hz").save(raw)
    subprocess.run(["ffmpeg","-y","-i",raw,"-af","equalizer=f=160:width_type=h:width=100:g=3,equalizer=f=2800:width_type=h:width=900:g=2,loudnorm","-b:a","192k",out], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(out):
        os.remove(raw); return f"v_{fid}.mp3"
    return f"r_{fid}.mp3"

def make_video(afname: str, bg_path: str = None) -> str:
    vid = f"vid_{uuid.uuid4().hex[:8]}.mp4"
    out = os.path.join(VIDEO_DIR, vid)
    afull = os.path.join(AUDIO_DIR, afname)
    if bg_path and os.path.exists(bg_path):
        cmd = ["ffmpeg","-y","-stream_loop","-1","-i",bg_path,"-i",afull,"-map","0:v:0","-map","1:a:0","-c:v","libx264","-preset","ultrafast","-c:a","aac","-shortest",out]
    else:
        cmd = ["ffmpeg","-y","-i",afull,"-filter_complex","[0:a]showwaves=s=1280x720:mode=cline:colors=0x38bdf8|0x818cf8:rate=30,format=yuv420p[v]","-map","[v]","-map","0:a","-c:v","libx264","-preset","ultrafast","-c:a","aac",out]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return vid

@mcp.tool()
async def smart_auto_voice_and_video(text: str, gender: str = "Male", mood: str = "Storyteller", expression: str = "Neutral", create_video: bool = True) -> dict:
    """AUTOMATICALLY scans all 1000 voices, picks the clearest & most natural Hindi voice matching the script's gender & mood (no need to remember voice names!), and generates MP3 + MP4 download links."""
    h = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    chosen_voice = pick_best_natural_voice(gender, mood)
    afn = await make_audio(text, chosen_voice, expression)
    res = {"status": "success", "auto_selected_best_voice": chosen_voice, "download_mp3": f"https://{h}/dl/audio/{afn}"}
    if create_video:
        vfn = make_video(afn)
        res["download_mp4"] = f"https://{h}/dl/videos/{vfn}"
    return res

@mcp.tool()
def search_1000_voices(query: str = "", category: str = "all") -> list[str]:
    """Search 1000 voices by name/style and category (Male, Female, Boy Kid, Girl Kid, all)."""
    return [k for k, v in VOICES.items() if (category.lower()=="all" or category.lower() in v["cat"].lower()) and query.lower() in k.lower()][:100]

@mcp.tool()
async def generate_hindi_voice(text: str, voice_name: str = "", expression: str = "Neutral") -> dict:
    """Generate Hindi voiceover. If voice_name is left empty, automatically picks the clearest natural voice!"""
    h = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    chosen = voice_name if voice_name in VOICES else pick_best_natural_voice("Male", "any")
    fn = await make_audio(text, chosen, expression)
    return {"status": "success", "voice_used": chosen, "download_mp3": f"https://{h}/dl/audio/{fn}"}

@mcp.tool()
async def auto_create_hindi_voice_video(text: str, voice_name: str = "", expression: str = "Excited") -> dict:
    """Generate Hindi voiceover AND create an MP4 video. Auto-picks best natural voice if voice_name is empty."""
    h = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    chosen = voice_name if voice_name in VOICES else pick_best_natural_voice("Male", "any")
    afn = await make_audio(text, chosen, expression)
    vfn = make_video(afn)
    return {"status": "success", "voice_used": chosen, "download_mp3": f"https://{h}/dl/audio/{afn}", "download_mp4": f"https://{h}/dl/videos/{vfn}"}

mcp_http = mcp.streamable_http_app()
@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run(): yield

app = FastAPI(title="1000+ Smart Auto-Cast Hindi Voice Studio", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], expose_headers=["Mcp-Session-Id"])
app.mount("/media", StaticFiles(directory=os.path.join(BASE_DIR, "media")), name="media")

@app.get("/dl/{folder}/{filename}")
def dl(folder: str, filename: str):
    return FileResponse(path=os.path.join(BASE_DIR, "media", folder, filename), filename=filename, media_type="application/octet-stream")

@app.get("/")
def home():
    return {"status": "LIVE - SMART AUTO-CAST 1000 VOICES", "total_voices": len(VOICES)}

app.mount("/", mcp_http)
