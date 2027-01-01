import os, re, uuid, random, asyncio, base64, wave, subprocess, urllib.request, urllib.error, json
from voices_db import pick_voice

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR, VIDEO_DIR = os.path.join(BASE_DIR, "media", "audio"), os.path.join(BASE_DIR, "media", "videos")
os.makedirs(AUDIO_DIR, exist_ok=True); os.makedirs(VIDEO_DIR, exist_ok=True)

def get_host() -> str:
    d = "one-hindi-voice-studio1-hindi-voice" + "." + "onrender.com"
    r = os.environ.get("RENDER_EXTERNAL_HOSTNAME", d).strip().replace("https://", "").replace("http://", "").rstrip("/")
    return r or d

def split_chunks(text: str, max_len: int = 800) -> list[str]:
    parts = re.split(r'(?<=[।.!?])\s+', text.strip())
    chunks, cur = [], ""
    for p in parts:
        if not p.strip(): continue
        if len(cur) + len(p) <= max_len: cur = (cur + " " + p).strip()
        else:
            if cur: chunks.append(cur)
            cur = p if len(p) <= max_len else p[:max_len]
    if cur: chunks.append(cur)
    return chunks or [text[:max_len]]

def pcm_to_mp3(pcm: bytes, out_mp3: str):
    wav_f = out_mp3 + ".wav"
    with wave.open(wav_f, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000); wf.writeframes(pcm)
    subprocess.run(["ffmpeg", "-y", "-i", wav_f, "-b:a", "192k", out_mp3], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(wav_f): os.remove(wav_f)

def concat_mp3(mp3_list: list[str], final_mp3: str):
    if len(mp3_list) == 1: os.replace(mp3_list[0], final_mp3); return
    lst_f = final_mp3 + ".txt"
    with open(lst_f, "w", encoding="utf-8") as f:
        for p in mp3_list: f.write(f"file '{p}'\n")
    subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst_f, "-c", "copy", final_mp3], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(lst_f): os.remove(lst_f)
    for p in mp3_list:
        if os.path.exists(p): os.remove(p)

def try_all_endpoints(payload: dict, key: str) -> bytes:
    s = chr(47)
    ai_h = "aiplatform" + "." + "googleapis.com"
    gl_h = "generativelanguage" + "." + "googleapis.com"
    targets = [
        ("https:" + s + s + ai_h + s + "v1beta1" + s + "publishers" + s + "google" + s + "models" + s + "gemini-2.5-flash-tts:generateContent?key=" + key, {"Content-Type": "application/json"}),
        ("https:" + s + s + ai_h + s + "v1beta1" + s + "publishers" + s + "google" + s + "models" + s + "gemini-2.5-flash-preview-tts:generateContent?key=" + key, {"Content-Type": "application/json"}),
        ("https:" + s + s + gl_h + s + "v1beta" + s + "models" + s + "gemini-2.5-flash-preview-tts:generateContent", {"Content-Type": "application/json", "x-goog-api-key": key}),
        ("https:" + s + s + gl_h + s + "v1beta" + s + "models" + s + "gemini-2.5-flash-tts:generateContent", {"Content-Type": "application/json", "x-goog-api-key": key}),
    ]
    last_e = "No response"
    for url, hdrs in targets:
        try:
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=hdrs)
            with urllib.request.urlopen(req, timeout=25) as resp:
                return base64.b64decode(json.loads(resp.read().decode("utf-8"))["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
        except urllib.error.HTTPError as he:
            msg = he.read().decode("utf-8", errors="ignore")[:180]
            last_e = f"HTTP {he.code}: {msg}"
            continue
        except Exception as e:
            last_e = str(e)[:150]
            continue
    raise RuntimeError(last_e)

async def make_audio(text: str, vname: str, style: str = "", strict: bool = True):
    mname, v = pick_voice(vname)
    raw_keys = os.environ.get("GEMINI_API_KEY", "").strip()
    keys = [k.strip().strip('"').strip("'") for k in raw_keys.split(",") if k.strip()]
    if not keys: raise RuntimeError("GEMINI_API_KEY missing in Render Environment.")
    random.shuffle(keys)
    act = style if style else v["acting"]
    chunks = split_chunks(text, 800)
    parts, eng_used, last_err = [], f"Gemini 2.5 Native Engine ({v['gemini']})", "none"
    for idx, ch in enumerate(chunks):
        if idx > 0: await asyncio.sleep(1.5)
        out_mp3 = os.path.join(AUDIO_DIR, f"c_{uuid.uuid4().hex[:8]}.mp3")
        ok = False
        payload = {"contents": [{"role": "user", "parts": [{"text": f"Perform this Hindi/Hinglish script like a real human voice actor with {act}. Put real life, emotion, and energy into every word:\n\n{ch}"}]}], "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v["gemini"]}}}}}
        for k in keys:
            try:
                pcm = await asyncio.to_thread(try_all_endpoints, payload, k)
                pcm_to_mp3(pcm, out_mp3)
                if os.path.exists(out_mp3) and os.path.getsize(out_mp3) > 1000:
                    ok = True; break
            except Exception as e:
                last_err = str(e)[:220]; continue
        if not ok:
            raise RuntimeError(f"Blocked Edge backup so Charlie never changes. Google exact detail: {last_err}")
        parts.append(out_mp3)
    final_fn = f"v_{uuid.uuid4().hex[:8]}.mp3"
    concat_mp3(parts, os.path.join(AUDIO_DIR, final_fn))
    return final_fn, eng_used

def make_video(afn: str) -> str:
    vid = f"vid_{uuid.uuid4().hex[:8]}.mp4"
    subprocess.run(["ffmpeg", "-y", "-i", os.path.join(AUDIO_DIR, afn), "-filter_complex", "[0:a]showwaves=s=1280x720:mode=cline:colors=0x38bdf8|0x818cf8:rate=30,format=yuv420p[v]", "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-b:a", "192k", os.path.join(VIDEO_DIR, vid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return vid
