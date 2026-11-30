import streamlit as st
from deep_translator import GoogleTranslator, MyMemoryTranslator

st.set_page_config(page_title="VoiceBridge", page_icon="🌉")

LANGUAGES = {
    "English": "en",
    "Tamil": "ta",
    "Hindi": "hi",
    "Telugu": "te",
}

@st.cache_data(show_spinner=False)
def translate_text(text, source_name, target_name):
    source_code = LANGUAGES[source_name]
    target_code = LANGUAGES[target_name]
    try:
        return GoogleTranslator(source=source_code, target=target_code).translate(text)
    except Exception:
        return MyMemoryTranslator(
            source=source_name.lower(),
            target=target_name.lower(),
        ).translate(text)

st.title("🌉 VoiceBridge")
st.write("Hello! This is my first Streamlit app.")

names = list(LANGUAGES.keys())

col1, col2 = st.columns(2)
with col1:
    source_name = st.selectbox("Form", names, index=0)
with col2:
    target_name = st.selectbox("To", names, index=1)

text = st.text_area("Type your text here", height= 150)

if st.button("Translator"):
    if text.strip() == "":
        st.warning("Please type something first.")
    elif source_name == target_name:
        st.info("Please choose two different languages.")
    else:
        try:
            translator = translate_text(text, source_name, target_name)
        except Exception as e:
            st.error(f"Translation failed: {e}")


