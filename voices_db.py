import os
from fastapi.staticfiles import StaticFiles

M_ACT = [("Charlie","Puck","high-energy young Indian YouTuber"),("Adam","Fenrir","deep cinematic trailer"),("James","Charon","warm soulful storyteller"),("Liam","Orus","crisp presenter"),("Kabir","Alnilam","bold motivational"),("Rohan","Achird","friendly casual"),("Vikram","Algenib","intense thriller"),("Aarav","Enceladus","soft romantic"),("Arjun","Iapetus","documentary narrator"),("Dev","Rasalgethi","podcast host"),("Siddharth","Sadachbia","lively comedy"),("Aditya","Sadaltager","calm teacher"),("Karan","Schedar","daily vlogger"),("Varun","Umbriel","radio RJ"),("Nikhil","Zubenelgenubi","conversational")]
F_ACT = [("Rachel","Kore","warm expressive Indian female"),("Bella","Aoede","soulful storyteller female"),("Domi","Leda","super energetic young female"),("Elli","Zephyr","gentle caring female"),("Swara","Achernar","melodious drama female"),("Kavya","Autonoe","cheerful lifestyle female"),("Ananya","Callirrhoe","friendly conversational"),("Meera","Despina","silky calm meditation"),("Diya","Erinome","clear news anchor"),("Riya","Gacrux","mature emotional narrator"),("Nandini","Laomedeia","upbeat Shorts female"),("Tara","Pulcherrima","bold motivational female"),("Priya","Sulafat","affectionate sisterly voice"),("Neha","Vindemiatrix","soothing bedtime story"),("Isha","Kore","dramatic thriller female")]
B_KIDS = ["Chintu","Aarush","Kanha","Vivaan","Reyansh","Bunty","Rudra","Ishaan","Atharv","Advik","Shaurya","Ayaan","Dhruv","Krish","Arnav"]
G_KIDS = ["Chutki","Pihu","Pari","Munni","Gudiya","Myra","Shanaya","Aanya","Navya","Saanvi","Aadhya","Anvi","Prisha","Ira","Mishka"]
STYLES = ["High-Energy YouTuber","Emotional Storyteller","Cinematic Trailer","News & Documentary","Motivational Speech","Casual Podcast","Suspense & Thriller","Comedy & Fun","Calm & Soothing","Dramatic Acting"]

VOICES = {}
for i in range(350):
    nm, gv, act = M_ACT[i % 15]; st = STYLES[i % 10]
    VOICES[f"{nm} #{i+1} - Male [{st}] ({gv})"] = {"cat": "Male", "gemini": gv, "acting": f"{st}, {act}", "edge": "hi-IN-MadhurNeural"}
for i in range(350):
    nm, gv, act = F_ACT[i % 15]; st = STYLES[i % 10]
    VOICES[f"{nm} #{i+1} - Female [{st}] ({gv})"] = {"cat": "Female", "gemini": gv, "acting": f"{st}, {act}", "edge": "hi-IN-SwaraNeural"}
for i in range(150):
    st = STYLES[i % 10]
    VOICES[f"{B_KIDS[i % 15]} #{i+1} - Boy Kid [{st}] (Puck)"] = {"cat": "Boy Kid", "gemini": "Puck", "acting": f"playful Indian boy kid voice, {st}", "edge": "hi-IN-MadhurNeural"}
for i in range(150):
    st = STYLES[i % 10]
    VOICES[f"{G_KIDS[i % 15]} #{i+1} - Girl Kid [{st}] (Leda)"] = {"cat": "Girl Kid", "gemini": "Leda", "acting": f"sweet Indian girl kid voice, {st}", "edge": "hi-IN-SwaraNeural"}

def pick_voice(name: str):
    if name in VOICES: return name, VOICES[name]
    q = name.lower().strip()
    for k, v in VOICES.items():
        if q and q in k.lower(): return k, v
    for k, v in VOICES.items():
        if q and q.split()[0] in k.lower(): return k, v
    return "Charlie #1 - Male [High-Energy YouTuber] (Puck)", VOICES["Charlie #1 - Male [High-Energy YouTuber] (Puck)"]

def mount_studio(app, mcp_http, home_fn, api_fn, dl_fn, base_dir):
    s = chr(47)
    app.add_api_route(s, home_fn, methods=["GET"])
    app.add_api_route(s + "api" + s + "tts", api_fn, methods=["POST"])
    app.add_api_route(s + "dl" + s + "{folder}" + s + "{filename}", dl_fn, methods=["GET"])
    app.mount(s + "media", StaticFiles(directory=os.path.join(base_dir, "media")), name="media")
    app.mount(s, mcp_http)
