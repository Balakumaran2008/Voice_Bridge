import io

import requests
import csv
from datetime import datetime
from zoneinfo import ZoneInfo
import speech_recognition as sr
import streamlit as st
from gtts import gTTS

st.set_page_config(page_title="VoiceBridge", page_icon="🌉")

LANGUAGES = {
    "English": "en",
    "Tamil": "ta",
    "Hindi": "hi",
    "Telugu": "te",
    "Malayalam": "ml",
    "Kannada": "kn",
}

CODE_TO_NAME = {code: name for name, code in LANGUAGES.items()}

SPEECH_CODES = {
    "English": "en-IN",
    "Tamil": "ta-IN",
    "Hindi": "hi-IN",
    "Telugu": "te-IN",
    "Malayalam": "ml-IN",
    "Kannada": "kn-IN",
}

GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_URL = "https://api.mymemory.translated.net/get"
GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
SARVAM_STT_URL = "httpa://api.sarvem.ai/speech-to -text"

EMERGENCY_PHRASES = [
    "I need medical help.",
    "Please call an ambulance.",
    "Where is the nearest hospital?",
    "I am in pain.",
    "I have chest pain.",
    "I cannot breathe.",
    "I am allergic to some medicines.",
    "Please call the police.",
    "I am lost. Please help me.",
    "Please speak slowly.",
]

# Add translations here ONLY after a native speaker has checked them.
# Format:  "English phrase": {"Tamil": "...", "Hindi": "..."},
VERIFIED_TRANSLATIONS = {}

def google_translate(text, source_code, target_code):
    response = requests.get(
        GOOGLE_URL,
        params={
            "client": "gtx",
            "sl": source_code,
            "tl": target_code,
            "dt": "t",
            "q": text,
        },
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()
    return "".join(part[0] for part in data[0] if part[0])


def mymemory_translate(text, source_code, target_code):
    response = requests.get(
        MYMEMORY_URL,
        params={"q": text, "langpair": f"{source_code}|{target_code}"},
        timeout=10,
    )
    response.raise_for_status()
    return response.json()["responseData"]["translatedText"]


@st.cache_data(show_spinner=False)
def translate_text(text, source_name, target_name):
    source_code = LANGUAGES[source_name]
    target_code = LANGUAGES[target_name]
    try:
        return google_translate(text, source_code, target_code), "Google"
    except Exception:
        return mymemory_translate(text, source_code, target_code), "MyMemory"


@st.cache_data(show_spinner=False)
def text_to_speech(text, language_name, slow = False):
    tts = gTTS(text=text, lang=LANGUAGES[language_name], slow=slow, timeout=10)
    audio_buffer = io.BytesIO()
    tts.write_to_fp(audio_buffer)
    return audio_buffer.getvalue()


def groq_speech_to_text(audio_bytes, language_name):
    api_key = st.secrets["GROQ_API_KEY"]
    data = {
        "model": "whisper-large-v3",
        "language": LANGUAGES[language_name],
        "response_format": "json",
        "temperature": 0,
    }
    if language_name == "English":
        data["prompt"] = "Hello, I need help. Where is the nearest hospital?"
    response = post_with_retry(
        GROQ_STT_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        files={"file": ("recording.wav", audio_bytes, "audio/wav")},
        data=data,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()["text"].strip()

def post_with_retry(url, attempts=2, **kwargs):
    last_error = None
    for attempt in range(attempts):
        try:
            return requests.post(url, **kwargs)
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            last_error = e
    raise last_error

def sarvam_speech_to_text(audio_bytes, language_name):
    api_key = st.secrets["SARVAM_API_KEY"]
    response = post_with_retry(
        SARVAM_STT_URL,
        headers = {"Api-subscription-key": api_key},
        files = {"file": ("recording.wav", audio_bytes, "audio/wav")},
        data = {
            "model": "saaras:v4",
            "mode": "transcribe",
            "language_code": SPEECH_CODES[language_name],
        },
        timeout=15,
    )
    if not response.ok:
        raise RuntimeError(f"HTTP {response.ststus_code}: {responds.text[:200]}")

    reply = response.json()
    if "transcript" not in reply:
        raise ValueError(f"Unexpected reply: {str(reply)[:150]}")
    return reply["transcript"].strip()


def google_speech_to_text(audio_bytes, language_name):
    recognizer = sr.Recognizer()
    recognizer.operation_timeout = 10
    with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
        audio = recognizer.record(source)
    return recognizer.recognize_google(audio, language=SPEECH_CODES[language_name])


@st.cache_data(show_spinner=False)
def speech_to_text(audio_bytes, language_name):
    problems = []
    recognizers = [
        ("Sarvam", sarvam_speech_to_text),
        ("Wisper (Groq)", groq_speech_to_text),
    ]
    for engine, function in recognizers:
        try:
            text = function(audio_bytes, language_name)
        except Exception as e:
            problems.append(f"{engine}: {type(e).__name__} {str(e)[:200]}")
        else:
            if problems:
                engine = f"{engine} (earlier fained: {' | '.join(problems)})"
            return text, engine
    text = google_speech_to_text(audio_bytes, language_name)
    return text, "Google (" + " | ".join(problems) + ")"

def sarvam_detect(audio_bytes):
    api_key = st.secrets["SARVAM_API_KEY"]
    response = post_with_retry(
        SARVAM_STT_URL,
        headers={"api-subscription-key": api_key},
        files={"file": ("recording.wav", audio_bytes, "audio/wav")},
        data={"model": "saaras:v4", "mode": "transcribe", "language_code": "unknown"},
        timeout=15,
    )
    if not response.ok:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
    reply = response.json()
    text = (reply.get("transcript") or "").strip()
    code = (reply.get("language_code") or "").split("-")[0]
    if not text or not code:
        raise ValueError(f"No language in reply: {str(reply)[:150]}")
    if code not in CODE_TO_NAME:
        raise ValueError(f"Detected language ({code}) is not supported yet")
    return text, CODE_TO_NAME[code]


def groq_detect(audio_bytes):
    api_key = st.secrets["GROQ_API_KEY"]
    response = post_with_retry(
        GROQ_STT_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        files={"file": ("recording.wav", audio_bytes, "audio/wav")},
        data={
            "model": "whisper-large-v3",
            "response_format": "verbose_json",
            "temperature": 0,
        },
        timeout=30,
    )
    if not response.ok:
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:200]}")
    reply = response.json()
    name = (reply.get("language") or "").capitalize()
    if name not in LANGUAGES:
        raise ValueError(f"Detected language ({name or 'unknown'}) is not supported yet")
    return reply["text"].strip(), name


@st.cache_data(show_spinner=False)
def detect_and_transcribe(audio_bytes):
    problems = []
    recognizers = [("Sarvam", sarvam_detect), ("Whisper (Groq)", groq_detect)]
    for engine, function in recognizers:
        try:
            text, language_name = function(audio_bytes)
        except Exception as e:
            problems.append(f"{engine}: {type(e).__name__} {str(e)[:150]}")
        else:
            if problems:
                engine = f"{engine} (earlier failed: {' | '.join(problems)})"
            return text, language_name, engine
    raise RuntimeError("Could not detect the language. " + " | ".join(problems))


def show_translation(text, source_name, target_name):
    if text.strip() == "":
        st.warning("Please type or say something first.")
        return
    if source_name == target_name:
        st.info("Please choose two different languages.")
        return

    try:
        with st.spinner("Translating..."):
            result, service = translate_text(text, source_name, target_name)
    except Exception as e:
        st.error(f"Translation failed: {e}")
        return

    st.success(result)
    st.caption(f"Translated by {service}")

    try:
        with st.spinner("Creating voice..."):
            audio_bytes = text_to_speech(result, target_name, slow_voice)
        st.audio(audio_bytes, format="audio/mp3")
    except Exception as e:
        st.warning(f"Translation worked, but voice failed: {e}")

def get_emergency_text(phrase, target_name):
    if target_name == "English":
        return phrase, "Built-in"
    verified = VERIFIED_TRANSLATIONS.get(phrase, {}).get(target_name)
    if verified:
        return verified, "Verified"
    text, service = translate_text(phrase, "English", target_name)
    return text, f"Live translation by {service} (not yet verified)"


st.title("🌉 VoiceBridge")
st.write("Translate between Indian languages, by typing or speaking.")

with st.sidebar:
    st.header("Settings")
    slow_voice = st.checkbox("🐢 Slow voice (easier to follow)")
    st.divider()
    st.caption(
        "🔒 Privacy: nothing is saved. When you speak, your recording is sent "
        "to speech services to be turned into text, and the text is sent to "
        "translation services"
    )
    st.caption(
        "⚠️ Machine translation can make mistakes. In an emergency, show your "
        "screen to the helper and confirm theu understand"
    )

names = list(LANGUAGES.keys())

col1, col2 = st.columns(2)
with col1:
    source_name = st.selectbox("From", names, index=0)
with col2:
    target_name = st.selectbox("To", names, index=1)

tab_type, tab_speak, tab_conversation, tab_emergency = st.tabs(
    ["⌨️ Type", "🎤 Speak", "💬 Conversation", "🚨 Emergency"]
)

with tab_type:
    typed_text = st.text_area("Type your text here", height=150)
    if st.button("Translate"):
        show_translation(typed_text, source_name, target_name)

with tab_speak:
    auto_detect = st.checkbox("🌐 Detect the spoken language automatically", key="auto_detect")
    if auto_detect:
        st.write(
            f"Press the microphone and speak in **any** of the six languages. "
            f"It will be translated into **{target_name}**."
        )
    else:
        st.write(f"Press the microphone, speak in **{source_name}**, then stop.")

    recording = st.audio_input("Record your voice")
    if recording is not None:
        audio_bytes_in = recording.getvalue()
        spoken_name = source_name
        try:
            with st.spinner("Listening..."):
                if auto_detect:
                    heard_text, spoken_name, engine = detect_and_transcribe(audio_bytes_in)
                else:
                    heard_text, engine = speech_to_text(audio_bytes_in, source_name)
        except sr.UnknownValueError:
            st.warning("Sorry, I couldn't understand that. Please speak clearly and try again.")
        except sr.RequestError as e:
            st.error(f"The speech service is not reachable right now: {e}")
        except Exception as e:
            st.error(f"Voice input failed: {e}")
            
            if auto_detect:
                st.success(f"Detected language: **{spoken_name}**")
            st.caption(f"Recognized by {engine}")
            edited_text = st.text_area(
                "Check what I heard. Fix any mistakes, then press Translate.",
                value=heard_text,
                key=f"heard_{auto_detect}_{hash(audio_bytes_in)}",
            )
            if st.button("Translate", key="translate_spoken"):
                show_translation(edited_text, spoken_name, target_name)


with tab_emergency:
    st.error("India emergency number: **112**  .  Ambulance: **108** (check your state)")
    st.link_button("Find hospitals near me", "https://www.google.com/maps/search/hospital+near+me")
    st.warning(
        f"Tap a phrase. It will be shown big and spoken in **{target_name}**. "
        "Show your screen to the person helping you."
    )

    chosen = None
    columns = st.columns(2)
    for i, phrase in enumerate(EMERGENCY_PHRASES):
        with columns[i % 2]:
            if st.button(phrase, key=f"emergency_{i}"):
                chosen = phrase

    if chosen is not None:
        try:
            emergency_text, origin = get_emergency_text(chosen, target_name)
        except Exception as e:
            st.error(f"Could not translate: {e}")
        else:
            st.markdown(f"# {emergency_text}")
            st.caption(f"{chosen}  ·  {origin}")
            try:
                emergency_audio = text_to_speech(emergency_text, target_name, slow_voice)
                st.audio(emergency_audio, format="audio/mp3", autoplay=True)
            except Exception as e:
                st.warning(f"The text is shown, but the voice failed: {e}")

with tab_conversation:
    if "conversation" not in st.session_state:
        st.session_state.conversation = []
    if "turn" not in st.session_state:
        st.session_state.turn = 0
    if "play_index" not in st.session_state:
        st.session_state.play_index = None

    if source_name == target_name:
        st.info("Choose two different languages in From and To at the top.")
    else:
        st.write(
            f" **Person A** speaks **{source_name}**   ·   "
            f" **Person B** speaks **{target_name}**"
        )

        for i, msg in enumerate(st.session_state.conversation):
            avatar = "🔵" if msg["speaker"] == "A" else "🟠"
            with st.chat_message("user", avatar=avatar):
                st.write(f"**{msg['from_name']}:** {msg['heard']}")
                st.markdown(f"**{msg['to_name']}:** {msg['translated']}")
                st.audio(
                    msg["voice"],
                    format="audio/mp3",
                    autoplay=(i == st.session_state.play_index),
                )
        st.session_state.play_index = None

        if st.session_state.conversation:
            if st.button("Clear conversation"):
                st.session_state.conversation = []
                st.session_state.turn += 1
                st.rerun()

        turn = st.session_state.turn
        col_a, col_b = st.columns(2)
        with col_a:
            rec_a = st.audio_input(f"🔵 Person A: speak {source_name}", key=f"rec_a_{turn}")
        with col_b:
            rec_b = st.audio_input(f"🟠 Person B: speak {target_name}", key=f"rec_b_{turn}")

        recording = None
        if rec_a is not None:
            speaker, recording, from_name, to_name = "A", rec_a, source_name, target_name
        elif rec_b is not None:
            speaker, recording, from_name, to_name = "B", rec_b, target_name, source_name

        if recording is not None:
            audio_in = recording.getvalue()
            try:
                with st.spinner("Listening..."):
                    heard, engine = speech_to_text(audio_in, from_name)
            except sr.UnknownValueError:
                st.warning("Sorry, I couldn't understand that. Please try again.")
            except Exception as e:
                st.error(f"Voice input failed: {e}")
            else:
                st.caption(f"Person {speaker} · Recognized by {engine}")
                edited = st.text_area(
                    f"Check what was heard in {from_name}. Fix any mistakes, then press Send.",
                    value=heard,
                    key=f"conv_heard_{turn}_{hash(audio_in)}",
                )
                if st.button("Send", key=f"conv_send_{turn}"):
                    if edited.strip() == "":
                        st.warning("The message is empty. Please type or record something.")
                    else:
                        try:
                            with st.spinner("Translating..."):
                                translated, service = translate_text(edited, from_name, to_name)
                                voice = text_to_speech(translated, to_name, slow_voice)
                        except Exception as e:
                            st.error(f"Something went wrong: {e}")
                        else:
                            st.session_state.conversation.append(
                                {
                                    "speaker": speaker,
                                    "from_name": from_name,
                                    "to_name": to_name,
                                    "heard": edited,
                                    "translated": translated,
                                    "voice": voice,
                                }
                            )
                            st.session_state.play_index = len(st.session_state.conversation) - 1
                            st.session_state.turn += 1
                            st.rerun()