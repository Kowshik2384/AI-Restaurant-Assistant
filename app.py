"""Run with: streamlit run app.py"""

import streamlit as st

from piada.config import IMAGES_DIR, OWNER_PASSWORD
from piada.session import euros, get_store, session_id
from piada.store import cart_total

st.set_page_config(page_title="MammaChePiada!", page_icon="🥙", layout="wide")
st.logo(str(IMAGES_DIR / "Picture2.png"), size="large")

cart_page = st.Page("views/cart.py", title="Cart", icon="🛒")
pages = [
    st.Page("views/home.py", title="Home", icon="🏠", default=True),
    st.Page("views/menu.py", title="Menu", icon="📖"),
    st.Page("views/assistant.py", title="Assistant", icon="💬"),
    cart_page,
]
if OWNER_PASSWORD:
    pages.append(st.Page("views/owner.py", title="Owner", icon="📊"))
page = st.navigation(pages)
page.run()

# Drawn after the page so that it includes anything the page just added.
with st.sidebar:
    lines = get_store().cart(session_id())
    st.subheader("Your cart")
    if lines:
        for line in lines:
            st.write(f"{line.quantity} × {line.product.name}")
        st.write(f"**Total: {euros(cart_total(lines))}**")
        st.page_link(cart_page, label="Go to checkout")
    else:
        st.caption("Nothing here yet.")
