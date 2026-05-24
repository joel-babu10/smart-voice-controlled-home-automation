import speech_recognition as sr
import pyttsx3
import requests
import datetime
import schedule
import time
import smtplib
import webbrowser
import threading
import pyperclip
import psutil
import json
import os
from email.message import EmailMessage
from serpapi import GoogleSearch

# ─────────────────────────────────────────────
# CONFIG — edit these
# ─────────────────────────────────────────────
CONFIG = {
    "wake_word": "jarvis",
    "user_name": "Joel",
    "city": "Mavelikara",
    "emergency_contact": {
        "name": "Mom",
        "phone": "+919876543210",   # for display/SMS stub
        "email": "mom@example.com"
    },
    "caregiver_email": "caregiver@example.com",
    "speed_dial": {
        "mom":       "+919876543210",
        "doctor":    "+911234567890",
        "ambulance": "108",
        "police":    "100",
        "fire":      "101",
    },
    "medicines": [
        {"name": "Blood Pressure Tablet", "time": "08:00"},
        {"name": "Vitamin D",             "time": "13:00"},
        {"name": "Sleep Pill",            "time": "21:30"},
    ],
    "serpapi_key": "YOUR_SERPAPI_KEY",
    "weather_key":  "35ee442fe9f2fba2c30670f85be2b26d",
    "notes_file":   "voice_notes.txt",
    "health_log":   "health_log.json",
}

# ─────────────────────────────────────────────
# ENGINE SETUP
# ─────────────────────────────────────────────
engine = pyttsx3.init()
engine.setProperty('rate', 145)
engine.setProperty('volume', 1.0)

last_command   = ""
sleep_mode     = False
reminder_threads = []

# ─────────────────────────────────────────────
# CORE: SPEAK / LISTEN
# ─────────────────────────────────────────────
def speak(text, calm=False):
    if sleep_mode and not calm:
        engine.setProperty('rate', 120)
        engine.setProperty('volume', 0.6)
    else:
        engine.setProperty('rate', 145)
        engine.setProperty('volume', 1.0)
    print(f"🗣️  Jarvis: {text}")
    engine.say(text)
    engine.runAndWait()

def listen(prompt=None, timeout=8):
    global last_command
    recognizer = sr.Recognizer()
    if prompt:
        speak(prompt)
    with sr.Microphone() as source:
        print("🎤 Listening...")
        recognizer.adjust_for_ambient_noise(source, duration=0.5)
        try:
            audio = recognizer.listen(source, timeout=timeout)
            command = recognizer.recognize_google(audio).lower()
            print(f"🗣️  You: {command}")
            last_command = command
            return command
        except sr.WaitTimeoutError:
            return None
        except sr.UnknownValueError:
            speak("I didn't catch that.")
            return None
        except sr.RequestError:
            speak("Speech service unavailable.")
            return None

# ─────────────────────────────────────────────
# 🆘 SOS EMERGENCY
# ─────────────────────────────────────────────
def sos_emergency():
    ec = CONFIG["emergency_contact"]
    speak(f"SOS activated! Alerting {ec['name']} and sending emergency notification now. Stay calm, {CONFIG['user_name']}.")
    
    # Get rough location via IP
    try:
        loc = requests.get("https://ipapi.co/json/", timeout=5).json()
        location_str = f"{loc.get('city','Unknown')}, {loc.get('region','')}, {loc.get('country_name','')}"
    except:
        location_str = CONFIG["city"]

    timestamp = datetime.datetime.now().strftime("%I:%M %p, %d %b %Y")
    body = (
        f"⚠️ EMERGENCY ALERT ⚠️\n\n"
        f"User: {CONFIG['user_name']}\n"
        f"Time: {timestamp}\n"
        f"Location (approx.): {location_str}\n\n"
        f"This is an automated SOS from Jarvis Assistant.\n"
        f"Please contact {CONFIG['user_name']} immediately.\n"
        f"Emergency phone: {ec['phone']}"
    )

    # Email SOS to caregiver
    send_email(
        recipient=CONFIG["caregiver_email"],
        subject=f"🆘 SOS ALERT from {CONFIG['user_name']}",
        body=body
    )

    # Open emergency call (works on Android via ADB or phone-linked PC)
    # Fallback: open dialer link
    webbrowser.open(f"tel:{ec['phone']}")
    speak(f"SOS sent. I've emailed your caregiver and am opening a call to {ec['name']}.")

# ─────────────────────────────────────────────
# 💊 MEDICINE REMINDERS
# ─────────────────────────────────────────────
def medicine_reminder(name):
    for _ in range(3):  # Repeat 3 times until confirmed
        speak(f"Medicine reminder! It's time to take your {name}. Say 'taken' or 'skip'.")
        response = listen(timeout=15)
        if response and "taken" in response:
            speak(f"Great! I've marked {name} as taken. Stay healthy!")
            log_medicine_taken(name)
            return
        elif response and "skip" in response:
            speak(f"Skipping {name} for now. Please remember to consult your doctor.")
            return
        time.sleep(60)  # Wait 1 min before repeating
    speak(f"No response for {name}. Notifying your caregiver.")
    send_email(CONFIG["caregiver_email"], f"⚠️ Missed Medicine: {name}",
               f"{CONFIG['user_name']} may have missed their {name} dose at {datetime.datetime.now().strftime('%I:%M %p')}.")

def log_medicine_taken(name):
    log = []
    if os.path.exists("medicine_log.json"):
        with open("medicine_log.json") as f:
            log = json.load(f)
    log.append({"medicine": name, "time": datetime.datetime.now().isoformat(), "status": "taken"})
    with open("medicine_log.json", "w") as f:
        json.dump(log, f, indent=2)

def setup_medicine_schedule():
    for med in CONFIG["medicines"]:
        schedule.every().day.at(med["time"]).do(medicine_reminder, name=med["name"])
        speak(f"Scheduled {med['name']} reminder at {med['time']}.", calm=True)

    def run_schedule():
        while True:
            schedule.run_pending()
            time.sleep(30)

    t = threading.Thread(target=run_schedule, daemon=True)
    t.start()

# ─────────────────────────────────────────────
# 🩺 HEALTH CHECK-IN
# ─────────────────────────────────────────────
def health_checkin():
    speak("Starting your daily health check-in.")
    log = {"timestamp": datetime.datetime.now().isoformat()}

    speak("On a scale of 1 to 10, how is your pain level today?")
    log["pain"] = listen() or "not recorded"

    speak("How are you feeling overall? For example: good, tired, dizzy, anxious.")
    log["mood"] = listen() or "not recorded"

    speak("Did you sleep well last night? Say yes or no.")
    log["sleep"] = listen() or "not recorded"

    speak("Any new symptoms today?")
    log["symptoms"] = listen() or "none"

    # Save log
    all_logs = []
    if os.path.exists(CONFIG["health_log"]):
        with open(CONFIG["health_log"]) as f:
            all_logs = json.load(f)
    all_logs.append(log)
    with open(CONFIG["health_log"], "w") as f:
        json.dump(all_logs, f, indent=2)

    speak("Health check-in complete. Your data has been saved. Take care of yourself!")

# ─────────────────────────────────────────────
# 📞 SPEED DIAL
# ─────────────────────────────────────────────
def speed_dial(command):
    for name, number in CONFIG["speed_dial"].items():
        if name in command:
            speak(f"Calling {name} now.")
            webbrowser.open(f"tel:{number}")
            return True
    return False

# ─────────────────────────────────────────────
# 🧭 NAVIGATION
# ─────────────────────────────────────────────
def navigate(command):
    destination = command.replace("directions to", "").replace("navigate to", "").replace("take me to", "").strip()
    if destination:
        speak(f"Opening directions to {destination}.")
        query = destination.replace(" ", "+")
        webbrowser.open(f"https://www.google.com/maps/dir/?api=1&destination={query}")
    else:
        speak("Where would you like to go?")
        dest = listen()
        if dest:
            navigate("directions to " + dest)

# ─────────────────────────────────────────────
# 📝 VOICE NOTES
# ─────────────────────────────────────────────
def take_voice_note():
    speak("What would you like to note down?")
    note = listen()
    if note:
        timestamp = datetime.datetime.now().strftime("%d %b %Y, %I:%M %p")
        entry = f"[{timestamp}] {note}\n"
        with open(CONFIG["notes_file"], "a") as f:
            f.write(entry)
        speak("Note saved.")

def read_last_notes(count=3):
    if not os.path.exists(CONFIG["notes_file"]):
        speak("You have no notes yet.")
        return
    with open(CONFIG["notes_file"]) as f:
        lines = f.readlines()
    recent = lines[-count:]
    speak(f"Here are your last {len(recent)} notes.")
    for line in recent:
        speak(line.strip())

# ─────────────────────────────────────────────
# 📖 READ ALOUD (clipboard)
# ─────────────────────────────────────────────
def read_aloud():
    try:
        text = pyperclip.paste()
        if text.strip():
            speak("Reading from clipboard.")
            # Read in chunks to avoid TTS overload
            words = text.split()
            chunk_size = 50
            for i in range(0, len(words), chunk_size):
                chunk = " ".join(words[i:i+chunk_size])
                speak(chunk)
        else:
            speak("Clipboard is empty.")
    except Exception:
        speak("Could not read clipboard.")

# ─────────────────────────────────────────────
# ⏰ CUSTOM REMINDERS
# ─────────────────────────────────────────────
def set_reminder(command):
    # Parse: "remind me to drink water in 30 minutes"
    try:
        parts = command.split("remind me to")
        task = parts[1].split(" in ")[0].strip()
        delay_str = parts[1].split(" in ")[1].strip()
        minutes = int(''.join(filter(str.isdigit, delay_str)))
        speak(f"Okay, I'll remind you to {task} in {minutes} minutes.")

        def trigger():
            time.sleep(minutes * 60)
            speak(f"Reminder: {task}!")

        t = threading.Thread(target=trigger, daemon=True)
        t.start()
    except Exception:
        speak("Sorry, I couldn't set that reminder. Try saying: remind me to drink water in 30 minutes.")

# ─────────────────────────────────────────────
# 🔋 BATTERY / SYSTEM STATUS
# ─────────────────────────────────────────────
def system_status():
    battery = psutil.sensors_battery()
    if battery:
        pct = int(battery.percent)
        charging = "and charging" if battery.power_plugged else "and not charging"
        speak(f"Battery is at {pct} percent {charging}.")
    else:
        speak("Battery information not available.")

    cpu = psutil.cpu_percent(interval=1)
    mem = psutil.virtual_memory().percent
    speak(f"CPU usage is {cpu} percent and memory usage is {mem} percent.")

# ─────────────────────────────────────────────
# 🏠 SMART HOME STUBS (extend with your IoT API)
# ─────────────────────────────────────────────
def smart_home(command):
    actions = {
        "turn on lights":  "Lights turned on.",
        "turn off lights": "Lights turned off.",
        "lock door":       "Door locked.",
        "unlock door":     "Door unlocked.",
        "turn on fan":     "Fan turned on.",
        "turn off fan":    "Fan turned off.",
        "call nurse":      "Nurse call button activated.",
    }
    for phrase, response in actions.items():
        if phrase in command:
            speak(response)
            # TODO: replace with real API call e.g. requests.post(HOME_API, json={"action": phrase})
            return True
    return False

# ─────────────────────────────────────────────
# 😴 SLEEP MODE
# ─────────────────────────────────────────────
def toggle_sleep_mode():
    global sleep_mode
    sleep_mode = not sleep_mode
    if sleep_mode:
        speak("Sleep mode on. I'll be quieter. Say Jarvis to wake me.", calm=True)
    else:
        speak("Good morning! I'm fully active again.")

# ─────────────────────────────────────────────
# EXISTING FEATURES (preserved)
# ─────────────────────────────────────────────
def get_weather(city=None):
    city = city or CONFIG["city"]
    url = f"http://api.openweathermap.org/data/2.5/weather?q={city}&appid={CONFIG['weather_key']}&units=metric"
    try:
        response = requests.get(url, timeout=5).json()
        if response.get("main"):
            temp = response["main"]["temp"]
            desc = response["weather"][0]["description"]
            speak(f"Weather in {city}: {desc}, {temp}°C.")
        else:
            speak("Couldn't get the weather.")
    except:
        speak("Weather service unavailable.")

def get_time():
    now = datetime.datetime.now().strftime("%I:%M %p")
    speak(f"The current time is {now}.")

def get_date():
    today = datetime.datetime.now().strftime("%A, %d %B %Y")
    speak(f"Today is {today}.")

def search_web(query):
    params = {"q": query, "api_key": CONFIG["serpapi_key"]}
    try:
        results = GoogleSearch(params).get_dict()
        if "organic_results" in results:
            first = results["organic_results"][0]
            speak(f"Found: {first['title']}. Opening now.")
            webbrowser.open(first["link"])
        else:
            speak("No results found.")
    except:
        speak("Search failed.")

def send_email(recipient, subject, body):
    EMAIL_ADDRESS  = os.getenv("EMAIL_USER")
    EMAIL_PASSWORD = os.getenv("EMAIL_PASS")
    if not EMAIL_ADDRESS or not EMAIL_PASSWORD:
        speak("Email credentials missing.")
        return
    msg = EmailMessage()
    msg["From"]    = EMAIL_ADDRESS
    msg["To"]      = recipient
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(EMAIL_ADDRESS, EMAIL_PASSWORD)
            server.send_message(msg)
        speak("Email sent.")
    except Exception as e:
        speak("Failed to send email.")
        print(e)

# ─────────────────────────────────────────────
# COMMAND ROUTER
# ─────────────────────────────────────────────
def handle_command(command):
    global last_command

    if not command:
        return

    # — SOS (highest priority) —
    if any(w in command for w in ["sos", "emergency", "help me", "i need help", "call ambulance"]):
        sos_emergency()

    # — Medicine —
    elif any(w in command for w in ["medicine", "pill", "tablet", "medication", "remind medicine"]):
        speak("Medicine schedule is active. Say the name of a medicine to log it as taken, or I'll remind you automatically.")

    # — Health check-in —
    elif any(w in command for w in ["health check", "check in", "how am i", "daily report"]):
        health_checkin()

    # — Navigation —
    elif any(w in command for w in ["directions to", "navigate to", "take me to"]):
        navigate(command)

    # — Speed dial —
    elif any(w in command for w in ["call mom", "call doctor", "call police", "call ambulance", "call fire", "call nurse"]):
        if not speed_dial(command):
            speak("Contact not found in speed dial.")

    # — Voice notes —
    elif any(w in command for w in ["take a note", "note this", "remember this", "save note"]):
        take_voice_note()
    elif any(w in command for w in ["read notes", "my notes", "show notes"]):
        read_last_notes()

    # — Read aloud —
    elif any(w in command for w in ["read aloud", "read clipboard", "read this"]):
        read_aloud()

    # — Reminders —
    elif "remind me" in command:
        set_reminder(command)

    # — Smart home —
    elif smart_home(command):
        pass

    # — System status —
    elif any(w in command for w in ["battery", "system status", "how is my computer"]):
        system_status()

    # — Sleep mode —
    elif any(w in command for w in ["sleep mode", "quiet mode", "go to sleep"]):
        toggle_sleep_mode()

    # — Repeat last —
    elif any(w in command for w in ["repeat", "say again", "what did you say"]):
        speak("Repeating: " + last_command) if last_command else speak("Nothing to repeat.")

    # — Weather —
    elif "weather" in command:
        get_weather()

    # — Time / Date —
    elif "time" in command:
        get_time()
    elif "date" in command or "today" in command:
        get_date()

    # — Email —
    elif "email" in command:
        speak("Who should I send the email to?")
        recipient = input("Enter recipient email: ")
        subject = listen("What is the subject?")
        body    = listen("What is the message?")
        if recipient and subject and body:
            send_email(recipient, subject, body)

    # — Search —
    elif any(w in command for w in ["search", "look up", "find"]):
        query = command.replace("search for","").replace("look up","").replace("find","").strip()
        search_web(query)

    # — Greetings —
    elif any(w in command for w in ["hello", "hi", "good morning", "good evening"]):
        hour = datetime.datetime.now().hour
        greeting = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
        speak(f"{greeting}, {CONFIG['user_name']}! How can I help you?")

    # — Exit —
    elif any(w in command for w in ["exit", "stop", "goodbye", "bye"]):
        speak(f"Goodbye, {CONFIG['user_name']}! Stay safe. Say Jarvis anytime you need me.")
        return False  # signal to break

    # — Fallback —
    else:
        speak("I'm not sure I understood. Should I search that online?")
        follow_up = listen()
        if follow_up and "yes" in follow_up:
            search_web(command)

    return True

# ─────────────────────────────────────────────
# WAKE WORD LOOP
# ─────────────────────────────────────────────
def interactive_mode():
    speak(f"Hello {CONFIG['user_name']}! I'm Jarvis, your assistant. How can I help you?")
    while True:
        command = listen()
        if command:
            result = handle_command(command)
            if result is False:
                break

def wake_up():
    setup_medicine_schedule()
    recognizer = sr.Recognizer()
    print(f"🔵 Say '{CONFIG['wake_word'].capitalize()}' to wake me up...")
    with sr.Microphone() as source:
        recognizer.adjust_for_ambient_noise(source)
        while True:
            try:
                audio = recognizer.listen(source)
                command = recognizer.recognize_google(audio).lower()
                if CONFIG["wake_word"] in command:
                    interactive_mode()
            except sr.UnknownValueError:
                continue
            except sr.RequestError:
                speak("Microphone issue.")
                break
            except KeyboardInterrupt:
                speak("Shutting down. Goodbye!")
                break

# ─────────────────────────────────────────────
if __name__ == "__main__":
    wake_up()
