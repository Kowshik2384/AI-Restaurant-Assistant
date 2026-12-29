import streamlit as st

from restaurant.session import get_store, session_id
from restaurant.store import StoreError, cart_total, rupees

store, session = get_store(), session_id()
st.title("Your cart")

if order := st.session_state.pop("last_order", None):
    st.success(f"Dhanyavaad, {order.customer_name}! Order #{order.id} is confirmed.")
    for line in order.lines:
        st.write(f"{line.quantity} × {line.product.name}: {rupees(line.total)}")
    st.write(f"**Total: {rupees(order.total)}**")
    st.stop()

lines = store.cart(session)
if not lines:
    st.info("Your cart is empty. Add something from the menu, or ask the assistant.")
    st.stop()


def update(name: str, key: str) -> None:
    try:
        store.set_quantity(session, name, st.session_state[key])
    except StoreError as error:
        st.toast(str(error), icon="⚠️")


for line in lines:
    # The key includes the quantity so the box follows changes made by the assistant.
    key = f"quantity-{line.product.id}-{line.quantity}"
    name, quantity, total, remove = st.columns([4, 2, 1, 1], vertical_alignment="center")
    name.markdown(f"**{line.product.name}**  \n{rupees(line.product.price)} each")
    quantity.number_input(
        f"Quantity of {line.product.name}",
        min_value=0,
        value=line.quantity,
        key=key,
        label_visibility="collapsed",
        on_change=update,
        args=(line.product.name, key),
    )
    total.write(rupees(line.total))
    if remove.button("Remove", key=f"remove-{line.product.id}"):
        store.set_quantity(session, line.product.name, 0)
        st.rerun()

st.subheader(f"Total: {rupees(cart_total(lines))}")
with st.form("checkout"):
    customer = st.text_input("Name for the order", max_chars=60)
    st.caption("This is a demo: no payment is taken and no food is prepared.")
    if st.form_submit_button("Place order", type="primary"):
        try:
            st.session_state.last_order = store.place_order(session, customer)
            st.rerun()
        except StoreError as error:
            st.error(str(error))
