import os
import uuid
import subprocess
from fastapi import FastAPI, Form, UploadFile, File, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
import edge_tts
from fastmcp import FastMCP

os.makedirs("/app/media/audio", exist_ok=True)
os.makedirs("/app/media/videos", exist_ok=True)

app = FastAPI(title="Hindi AI Voice & Video Studio")
app.mount("/media", StaticFiles(directory="/app/media"), name="media")

mcp = FastMCP("HindiVoiceVideoStudio")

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

async def synthesize_clean_audio(text: str, voice_label: str, expression: str = "Neutral", extra_rate: int = 0, extra_pitch: int = 0) -> str:
    voice_cfg = CUSTOM_HINDI_VOICES.get(voice_label, {"base": "hi-IN-SwaraNeural", "pitch": 0, "rate": 0})
    exp_cfg = EXPRESSIONS.get(expression, {"pitch_mod": 0, "rate_mod": 0})
    final_pitch = voice_cfg["pitch"] + exp_cfg["pitch_mod"] + extra_pitch
    final_rate = voice_cfg["rate"] + exp_cfg["rate_mod"] + extra_rate

    file_id = str(uuid.uuid4())[:8]
    raw_mp3 = f"/app/media/audio/raw_{file_id}.mp3"
    clean_mp3 = f"/app/media/audio/voice_{file_id}.mp3"
    clean_text = text.replace("[Pause 1s]", "... ").replace("[Excited]", "").replace("[Slow]", "").replace("[Whisper]", "")

    communicate = edge_tts.Communicate(clean_text, voice_cfg["base"], rate=f"{final_rate:+d}%", pitch=f"{final_pitch:+d}Hz")
    await communicate.save(raw_mp3)

    cmd = ["ffmpeg", "-y", "-i", raw_mp3, "-af", "highpass=f=80,equalizer=f=3000:width_type=h:width=1000:g=3,loudnorm", "-ar", "48000", "-b:a", "192k", clean_mp3]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(raw_mp3):
        os.remove(raw_mp3)
    return f"/media/audio/voice_{file_id}.mp3"

def create_video_from_audio(audio_rel_path: str, bg_video_path: str = None) -> str:
    audio_full = f"/app{audio_rel_path}"
    vid_id = str(uuid.uuid4())[:8]
    out_vid = f"/app/media/videos/video_{vid_id}.mp4"

    if bg_video_path and os.path.exists(bg_video_path):
        if bg_video_path.lower().endswith((".jpg", ".jpeg", ".png")):
            cmd = ["ffmpeg", "-y", "-loop", "1", "-i", bg_video_path, "-i", audio_full, "-c:v", "libx264", "-tune", "stillimage", "-c:a", "aac", "-b:a", "192k", "-pix_fmt", "yuv420p", "-shortest", out_vid]
        else:
            cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", bg_video_path, "-i", audio_full, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "libx264", "-c:a", "aac", "-b:a", "192k", "-shortest", out_vid]
    else:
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
    space_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", os.environ.get("SPACE_HOST", "localhost:7860"))
    protocol = "https" if ("onrender.com" in space_host or "hf.space" in space_host) else "http"
    audio_path = await synthesize_clean_audio(text, voice_name, expression)
    return {"status": "success", "voice_used": voice_name, "download_mp3_url": f"{protocol}://{space_host}{audio_path}"}

@mcp.tool()
async def auto_create_hindi_voice_video(text: str, voice_name: str = "Aarohi - Hindi Female (Soft & Natural)", expression: str = "Happy / Cheerful") -> dict:
    """Automatically generate Hindi voiceover AND attach it into a ready-to-use MP4 video."""
    space_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", os.environ.get("SPACE_HOST", "localhost:7860"))
    protocol = "https" if ("onrender.com" in space_host or "hf.space" in space_host) else "http"
    audio_path = await synthesize_clean_audio(text, voice_name, expression)
    video_path = create_video_from_audio(audio_path)
    return {"status": "success", "voice_used": voice_name, "download_mp3_url": f"{protocol}://{space_host}{audio_path}", "download_mp4_video_url": f"{protocol}://{space_host}{video_path}"}

app.mount("/mcp", mcp.sse_app())

@app.get("/api/voices")
def get_voices():
    return {"voices": CUSTOM_HINDI_VOICES, "expressions": list(EXPRESSIONS.keys())}

@app.post("/api/generate")
async def api_generate(
    text: str = Form(...),
    voice: str = Form(...),
    expression: str = Form("Neutral"),
    rate: int = Form(0),
    pitch: int = Form(0),
    make_video: bool = Form(False),
    bg_file: UploadFile = File(None)
):
    audio_url = await synthesize_clean_audio(text, voice, expression, rate, pitch)
    video_url = None
    if make_video:
        bg_path = None
        if bg_file and bg_file.filename:
            ext = os.path.splitext(bg_file.filename)[1]
            bg_path = f"/app/media/videos/bg_{uuid.uuid4().hex[:6]}{ext}"
            with open(bg_path, "wb") as f:
                f.write(await bg_file.read())
        video_url = create_video_from_audio(audio_url, bg_path)
    return {"audio_url": audio_url, "video_url": video_url}

@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    host = request.headers.get("host", "https://onrender.com")
    proto = "https" if ("onrender.com" in host or "hf.space" in host) else "http"
    mcp_url = f"{proto}://{host}/mcp/sse"
    html = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Hindi AI Voice & Video Studio</title>
<script src="https://tailwindcss.com"></script>
</head>
<body class="bg-slate-950 text-white min-h-screen p-6 font-sans">
<div class="max-w-4xl mx-auto space-y-6">
  <div class="flex flex-wrap justify-between items-center bg-slate-900 p-5 rounded-2xl border border-slate-800">
    <div>
      <h1 class="text-2xl font-bold text-indigo-400">Hindi AI Voice & Video Studio</h1>
      <p class="text-xs text-slate-400">100% Free Unlimited • 200 Custom Hindi Voices • Auto Video Maker</p>
    </div>
    <div class="bg-slate-950 p-3 rounded-xl border border-emerald-500/40 text-xs">
      <div class="text-emerald-400 font-semibold mb-1">Claude Live MCP URL:</div>
