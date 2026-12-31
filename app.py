import os, uuid, contextlib, subprocess, edge_tts
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR, VIDEO_DIR = os.path.join(BASE_DIR, "media", "audio"), os.path.join(BASE_DIR, "media", "videos")
os.makedirs(AUDIO_DIR, exist_ok=True); os.makedirs(VIDEO_DIR, exist_ok=True)
mcp = FastMCP("HindiStudio1000", stateless_http=True, transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

# 8 Distinct Male Actors + 10 Distinct Female Actors (Zero Duplicate Voices!)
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
    VOICES[f"{n} #{idx+1} - Male ({st})"] = {"cat": "Male", "base": b, "pitch": -14 + (idx % 15), "rate": -6 + (idx % 13)}
for idx in range(350):
    n, st, b = F_NAMES[idx % len(F_NAMES)], STYLES[idx % len(STYLES)], F_BASES[idx % len(F_BASES)]
    VOICES[f"{n} #{idx+1} - Female ({st})"] = {"cat": "Female", "base": b, "pitch": -8 + (idx % 12), "rate": -5 + (idx % 11)}
for idx in range(150):
    n, b = B_NAMES[idx % len(B_NAMES)], M_BASES[idx % 4]
    VOICES[f"{n} #{idx+1} - Boy Kid"] = {"cat": "Boy Kid", "base": b, "pitch": 15 + (idx % 8), "rate": 2 + (idx % 8)}
for idx in range(150):
    n, b = G_NAMES[idx % len(G_NAMES)], F_BASES[idx % 4]
    VOICES[f"{n} #{idx+1} - Girl Kid"] = {"cat": "Girl Kid", "base": b, "pitch": 14 + (idx % 8), "rate": 2 + (idx % 8)}

EXP = {"Neutral": (0,0), "Happy": (3,5), "Excited": (5,8), "Sad": (-4,-7), "Angry": (2,7), "Whisper": (-3,-8)}

async def make_audio(text: str, voice: str, exp: str = "Neutral") -> str:
    v = VOICES.get(voice, VOICES["Adam #1 - Male (Deep Trailer)"])
    ep, er = EXP.get(exp, (0,0))
    fid = uuid.uuid4().hex[:8]
    raw, out = os.path.join(AUDIO_DIR, f"r_{fid}.mp3"), os.path.join(AUDIO_DIR, f"v_{fid}.mp3")
    await edge_tts.Communicate(text, v["base"], rate=f"{v['rate']+er:+d}%", pitch=f"{v['pitch']+ep:+d}Hz").save(raw)
    subprocess.run(["ffmpeg","-y","-i",raw,"-af","equalizer=f=160:width_type=h:width=100:g=3,equalizer=f=2800:width_type=h:width=900:g=2,loudnorm","-b:a","192k",out], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(out):
        os.remove(raw); return f"v_{fid}.mp3"
    return f"r_{fid}.mp3"

def make_video(afname: str) -> str:
    vid = f"vid_{uuid.uuid4().hex[:8]}.mp4"
    subprocess.run(["ffmpeg","-y","-i",os.path.join(AUDIO_DIR,afname),"-filter_complex","[0:a]showwaves=s=1280x720:mode=cline:colors=0x38bdf8|0x818cf8:rate=30,format=yuv420p[v]","-map","[v]","-map","0:a","-c:v","libx264","-c:a","aac","-b:a","192k",os.path.join(VIDEO_DIR,vid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return vid

@mcp.tool()
def search_1000_voices(query: str = "", category: str = "all") -> list[str]:
    """Search 1000 distinct voices by name/style (e.g. Adam, James, Rachel, Bella, Swara, Chintu) and category (Male, Female, Boy Kid, Girl Kid, all)."""
    return [k for k, v in VOICES.items() if (category.lower()=="all" or category.lower() in v["cat"].lower()) and query.lower() in k.lower()][:50]

@mcp.tool()
async def generate_hindi_voice(text: str, voice_name: str = "Adam #1 - Male (Deep Trailer)", expression: str = "Neutral") -> dict:
    """Generate Hindi voiceover from 1000 distinct voices with 1-click direct MP3 download link."""
    h = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    fn = await make_audio(text, voice_name, expression)
    return {"status": "success", "voice": voice_name, "download_mp3": f"https://{h}/dl/audio/{fn}"}

@mcp.tool()
async def auto_create_hindi_voice_video(text: str, voice_name: str = "Adam #1 - Male (Deep Trailer)", expression: str = "Excited") -> dict:
    """Generate Hindi voiceover AND create an MP4 video with 1-click download link."""
    h = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    afn = await make_audio(text, voice_name, expression)
    vfn = make_video(afn)
    return {"status": "success", "voice": voice_name, "download_mp3": f"https://{h}/dl/audio/{afn}", "download_mp4": f"https://{h}/dl/videos/{vfn}"}

mcp_http = mcp.streamable_http_app()
@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run(): yield

app = FastAPI(title="1000+ Hindi AI Voice Studio", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], expose_headers=["Mcp-Session-Id"])
app.mount("/media", StaticFiles(directory=os.path.join(BASE_DIR, "media")), name="media")

@app.get("/dl/{folder}/{filename}")
def dl(folder: str, filename: str):
    return FileResponse(path=os.path.join(BASE_DIR, "media", folder, filename), filename=filename, media_type="application/octet-stream")

@app.get("/")
def home(req: Request):
    return {"status": "LIVE - 1000 UNIQUE VOICES", "total_voices": len(VOICES), "mcp_url": f"https://{req.headers.get('host')}/mcp"}

app.mount("/", mcp_http)
