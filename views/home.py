import streamlit as st

from piada.config import IMAGES_DIR

intro, picture = st.columns([3, 2], gap="large", vertical_alignment="center")
with intro:
    st.title("Welcome to MammaChePiada!")
    st.write(
        "Warm piadine from Emilia-Romagna, filled to order. Browse the menu, or tell our"
        " AI assistant what you feel like eating and let it fill your cart."
    )
    chat, menu = st.columns(2)
    if chat.button("Ask the assistant", type="primary", width="stretch"):
        st.switch_page("views/assistant.py")
    if menu.button("Browse the menu", width="stretch"):
        st.switch_page("views/menu.py")
picture.image(str(IMAGES_DIR / "piadina.webp"))

st.divider()
stories = [
    ("piada.jpg", "La piada", "A traditional Italian flatbread, cooked on a hot griddle."),
    ("chiosco.jpg", "Il chiosco", "Our cosy kiosk, where every piada is made fresh."),
    ("ingredients.webp", "Gli ingredienti", "Simple, carefully chosen Italian ingredients."),
]
for column, (image, title, text) in zip(st.columns(3, gap="medium"), stories):
    column.image(str(IMAGES_DIR / image))
    column.subheader(title)
    column.write(text)
