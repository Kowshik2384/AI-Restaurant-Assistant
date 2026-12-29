import streamlit as st

from restaurant.config import IMAGES_DIR, RESTAURANT_NAME

intro, picture = st.columns([3, 2], gap="large", vertical_alignment="center")
with intro:
    st.title(f"Welcome to {RESTAURANT_NAME}!")
    st.write(
        "Tandoori breads, slow-cooked curries and crisp dosas, made fresh every day. Browse the"
        " menu, or tell our AI assistant what you feel like eating and let it fill your cart."
    )
    chat, menu = st.columns(2)
    if chat.button("Ask the assistant", type="primary", width="stretch"):
        st.switch_page("views/assistant.py")
    if menu.button("Browse the menu", width="stretch"):
        st.switch_page("views/menu.py")
picture.image(str(IMAGES_DIR / "hero.jpg"))

st.divider()
stories = [
    ("biryani.jpg", "Slow-cooked", "Biryani layered by hand with saffron and mint."),
    ("curry.jpg", "Rich curries", "Simmered for hours and finished to order."),
    ("spices.jpg", "Our own spices", "Roasted and ground to our grandmother's recipe."),
]
for column, (image, title, text) in zip(st.columns(3, gap="medium"), stories):
    column.image(str(IMAGES_DIR / image))
    column.subheader(title)
    column.write(text)

st.caption(
    "Photos from Wikimedia Commons, cropped: Ankur P (CC BY-SA 2.0), Mahi Tatavarty and Famartin"
    " (CC BY-SA 4.0), Amartyabag (CC BY-SA 3.0)."
)
