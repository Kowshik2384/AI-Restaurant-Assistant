import streamlit as st

from piada.session import euros, get_store, session_id
from piada.store import StoreError

ICONS = {
    "Piadina": "🥙", "Dessert": "🍫", "Salad": "🥗", "Bread": "🍞",
    "Condiment": "🫙", "Cheese": "🧀", "Meat": "🥓", "Vegetable": "🍆",
}  # fmt: skip

store = get_store()
products = store.products()

st.title("Our menu")
search, category, avoid, diet = st.columns([3, 2, 3, 2], vertical_alignment="bottom")
text = search.text_input("Search", placeholder="truffle, salad, cheese...")
chosen = category.selectbox("Category", ["All", *dict.fromkeys(p.category for p in products)])
allergens = avoid.multiselect("Avoid allergens", sorted({a for p in products for a in p.allergens}))
vegetarian = diet.toggle("Vegetarian only")

found = store.search(text, None if chosen == "All" else chosen, vegetarian, tuple(allergens))
st.caption(
    f"{len(found)} of {len(products)} dishes. If you have an allergy, please confirm with our"
    " staff before ordering."
)

for start in range(0, len(found), 3):
    for column, product in zip(st.columns(3), found[start : start + 3]):
        with column.container(border=True, height=270):
            st.markdown(f"**{ICONS.get(product.category, '🍽️')} {product.name}**")
            st.write(product.description)
            st.caption(
                f"{product.calories} kcal · {'Vegetarian · ' if product.vegetarian else ''}"
                f"Allergens: {', '.join(product.allergens) or 'none listed'}"
            )
            price, button = st.columns(2, vertical_alignment="center")
            price.markdown(f"**{euros(product.price)}**")
            sold_out = product.stock == 0
            if button.button(
                "Sold out" if sold_out else "Add",
                key=f"add-{product.id}",
                disabled=sold_out,
                width="stretch",
            ):
                try:
                    store.add_to_cart(session_id(), product.name)
                    st.toast(f"{product.name} added to your cart", icon="🛒")
                except StoreError as error:
                    st.toast(str(error), icon="⚠️")
