import requests
import streamlit as st

st.set_page_config(page_title="VoiceBridge", page_icon="🌉")

LANGUAGES = {
    "English": "en",
    "Tamil": "ta",
    "Hindi": "hi",
    "Telugu": "te",
    "Malayalam": "ml",
    "Kannada": "kn",
}

GOOGLE_URL = "https://translate.googleapis.com/translate_a/single"
MYMEMORY_URL = "https://api.mymemory.translated.net/get"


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


st.title("🌉 VoiceBridge")
st.write("Translate between Indian languages.")

names = list(LANGUAGES.keys())

col1, col2 = st.columns(2)
with col1:
    source_name = st.selectbox("From", names, index=0)
with col2:
    target_name = st.selectbox("To", names, index=1)

text = st.text_area("Type your text here", height=150)

if st.button("Translate"):
    if text.strip() == "":
        st.warning("Please type something first.")
    elif source_name == target_name:
        st.info("Please choose two different languages.")
    else:
        try:
            with st.spinner("Translating..."):
                result, service = translate_text(text, source_name, target_name)
            st.success(result)
            st.caption(f"Translated by {service}")
        except Exception as e:
            st.error(f"Translation failed: {e}")