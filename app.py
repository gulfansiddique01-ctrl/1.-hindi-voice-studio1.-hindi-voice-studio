import os
import uuid
import contextlib
import subprocess
from fastapi import FastAPI, Request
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

FEMALE_NAMES = ["Aarohi","Kavya","Ananya","Diya","Meera","Riya","Priya","Neha","Sneha","Pooja","Nandini","Isha","Tanvi","Shreya","Aditi","Kriti","Nisha","Swati","Anjali","Divya","Sonia","Komal","Simran","Trisha","Manya","Vani","Tara","Kiara","Avni","Suhani","Palak","Radha","Gauri","Sita","Maya","Roshni","Jyoti","Bhavna","Sakshi","Pallavi","Ritika","Garima","Payal","Charu","Barkha","Kiran","Megha","Sonal","Deepika","Alia"]
MALE_NAMES = ["Aarav","Kabir","Vikram","Rohan","Arjun","Dev","Siddharth","Aditya","Rahul","Karan","Aman","Varun","Nikhil","Vishal","Akash","Manish","Rajesh","Suresh","Deepak","Gaurav","Harsh","Yash","Pranav","Abhishek","Kartik","Mayank","Tushar","Sumit","Amit","Mohit","Ankit","Sahil","Kunal","Tarun","Pankaj","Neeraj","Dinesh","Rakesh","Manoj","Sanjay","Vikas","Ajay","Vijay","Ravi","Ashish","Naveen","Piyush","Sagar","Hemant","Lakshay"]
GIRL_CHILD_NAMES = ["Chutki","Pihu","Pari","Munni","Gudiya","Myra","Shanaya","Tara","Aanya","Navya","Saanvi","Aadhya","Anvi","Prisha","Riya","Ira","Mishka","Samaira","Zoya","Kyra","Nitya","Siya","Khushi","Mahi","Angel","Sweetie","Pinky","Mona","Sonu","Tanu","Chiku","Mini","Bittu","Golu","Mili","Ruhi","Kittu","Naina","Jiya","Bhumi","Chahat","Muskan","Gunjan","Ridhi","Sidhi","Ashi","Mishti","Laado","Kuhu","Piya"]
BOY_CHILD_NAMES = ["Chintu","Aarush","Vivaan","Reyansh","Kanha","Bunty","Rudra","Ishaan","Atharv","Advik","Shaurya","Kabir","Ayaan","Dhruv","Krish","Arnav","Vihaan","Aadi","Yug","Parth","Luv","Kush","Golu","Monty","Bittu","Sonu","Monu","Tinku","Raju","Bablu","Chotu","Minku","Sunny","Bunny","Rocky","Vicky","Lucky","Prince","Veer","Shiva","Om","Ram","Devu","Pappu","Guddu","Munna","Chinna","Nannu","Laddu","Champu"]

STYLES = ["Soft & Natural", "News Anchor", "Energetic YouTuber", "Emotional Storyteller", "Calm & Deep"]
CUSTOM_HINDI_VOICES = {}

for i, name in enumerate(FEMALE_NAMES):
    CUSTOM_HINDI_VOICES[f"{name} - Hindi Female ({STYLES[i % 5]})"] = {"category": "Female (50)", "base": "hi-IN-SwaraNeural", "pitch": (i % 11) - 5, "rate": ((i % 7) - 3) * 2}

for i, name in enumerate(MALE_NAMES):
    CUSTOM_HINDI_VOICES[f"{name} - Hindi Male ({STYLES[i % 5]})"] = {"category": "Male (50)", "base": "hi-IN-MadhurNeural", "pitch": (i % 13) - 7, "rate": ((i % 7) - 3) * 2}

for i, name in enumerate(GIRL_CHILD_NAMES):
    CUSTOM_HINDI_VOICES[f"{name} - Hindi Bacchi (Cute Girl)"] = {"category": "Bacchi - Girl Child (50)", "base": "hi-IN-SwaraNeural", "pitch": 18 + (i % 12), "rate": 6 + (i % 8)}

for i, name in enumerate(BOY_CHILD_NAMES):
    CUSTOM_HINDI_VOICES[f"{name} - Hindi Baccha (Cute Boy)"] = {"category": "Baccha - Boy Child (50)", "base": "hi-IN-MadhurNeural", "pitch": 22 + (i % 14), "rate": 8 + (i % 8)}

EXPRESSIONS = {
    "Neutral": {"pitch_mod": 0, "rate_mod": 0},
    "Happy / Cheerful": {"pitch_mod": 6, "rate_mod": 8},
    "Excited / Energetic": {"pitch_mod": 10, "rate_mod": 14},
    "Sad / Emotional": {"pitch_mod": -6, "rate_mod": -10},
    "Angry / Intense": {"pitch_mod": 4, "rate_mod": 12},
    "Whispering / Soft": {"pitch_mod": -4, "rate_mod": -12},
    "Storytelling / Calm": {"pitch_mod": -2, "rate_mod": -5},
}

async def synthesize_clean_audio(text: str, voice_label: str, expression: str = "Neutral") -> str:
    voice_cfg = CUSTOM_HINDI_VOICES.get(voice_label, {"base": "hi-IN-SwaraNeural", "pitch": 0, "rate": 0})
    exp_cfg = EXPRESSIONS.get(expression, {"pitch_mod": 0, "rate_mod": 0})
    final_pitch = voice_cfg["pitch"] + exp_cfg["pitch_mod"]
    final_rate = voice_cfg["rate"] + exp_cfg["rate_mod"]

    file_id = str(uuid.uuid4())[:8]
    raw_mp3 = os.path.join(AUDIO_DIR, f"raw_{file_id}.mp3")
    clean_mp3 = os.path.join(AUDIO_DIR, f"voice_{file_id}.mp3")
    clean_text = text.replace("[Pause 1s]", "... ").replace("[Excited]", "").replace("[Slow]", "").replace("[Whisper]", "")

    communicate = edge_tts.Communicate(clean_text, voice_cfg["base"], rate=f"{final_rate:+d}%", pitch=f"{final_pitch:+d}Hz")
    await communicate.save(raw_mp3)

    cmd = ["ffmpeg", "-y", "-i", raw_mp3, "-af", "highpass=f=80,equalizer=f=3000:width_type=h:width=1000:g=3,loudnorm", "-ar", "48000", "-b:a", "192k", clean_mp3]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if res.returncode == 0 and os.path.exists(clean_mp3):
        if os.path.exists(raw_mp3):
            os.remove(raw_mp3)
        return f"/media/audio/voice_{file_id}.mp3"
    return f"/media/audio/raw_{file_id}.mp3"

def create_video_from_audio(audio_rel_path: str) -> str:
    audio_full = os.path.join(BASE_DIR, audio_rel_path.lstrip("/"))
    vid_id = str(uuid.uuid4())[:8]
    out_vid = os.path.join(VIDEO_DIR, f"video_{vid_id}.mp4")

    cmd = ["ffmpeg", "-y", "-i", audio_full, "-filter_complex", "[0:a]showwaves=s=1280x720:mode=cline:colors=0x38bdf8|0x818cf8:rate=30,format=yuv420p[v]", "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-c:a", "aac", "-b:a", "192k", out_vid]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"/media/videos/video_{vid_id}.mp4"

@mcp.tool()
def list_hindi_voices(category: str = "all") -> list[str]:
    """List 200 Custom Hindi Voices. Categories: 'Female (50)', 'Male (50)', 'Bacchi - Girl Child (50)', 'Baccha - Boy Child (50)', or 'all'."""
    if category.lower() == "all":
        return list(CUSTOM_HINDI_VOICES.keys())[:50]
    return [k for k, v in CUSTOM_HINDI_VOICES.items() if category.lower() in v["category"].lower()]

@mcp.tool()
async def generate_hindi_voice(text: str, voice_name: str = "Aarohi - Hindi Female (Soft & Natural)", expression: str = "Neutral") -> dict:
    """Generate crystal-clear unlimited Hindi voiceover and return direct download URL."""
    space_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    audio_path = await synthesize_clean_audio(text, voice_name, expression)
    return {"status": "success", "voice_used": voice_name, "download_mp3_url": f"https://{space_host}{audio_path}"}

@mcp.tool()
async def auto_create_hindi_voice_video(text: str, voice_name: str = "Aarohi - Hindi Female (Soft & Natural)", expression: str = "Happy / Cheerful") -> dict:
    """Automatically generate Hindi voiceover AND attach it into a ready-to-use MP4 video."""
    space_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "https://onrender.com")
    audio_path = await synthesize_clean_audio(text, voice_name, expression)
    video_path = create_video_from_audio(audio_path)
    return {"status": "success", "voice_used": voice_name, "download_mp3_url": f"https://{space_host}{audio_path}", "download_mp4_video_url": f"https://{space_host}{video_path}"}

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

@app.get("/")
def home(request: Request):
    host = request.headers.get("host", "https://onrender.com")
    return {
        "status": "LIVE & RUNNING",
        "total_hindi_voices": len(CUSTOM_HINDI_VOICES),
        "claude_mcp_url": f"https://{host}/mcp"
    }

app.mount("/", mcp_http)
