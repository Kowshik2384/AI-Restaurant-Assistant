# 🥙 MammaChePiada: AI restaurant assistant

[![Tests](https://github.com/Kowshik2384/AI-Restaurant-Assistant/actions/workflows/tests.yml/badge.svg)](https://github.com/Kowshik2384/AI-Restaurant-Assistant/actions/workflows/tests.yml)

A restaurant web app with an AI agent that recommends dishes, answers questions about
allergens and food safety, and fills the customer's cart. Built with Streamlit and LangChain.

## What it does

- **Assistant:** chat in natural language. The agent searches the menu, reads the
  restaurant's PDFs and updates the cart, streaming its reply as it works.
- **Menu:** search and filter 30 dishes by category, allergen or vegetarian diet.
- **Cart and checkout:** stock is checked when the order is placed. No payment is taken.
- **Owner dashboard:** revenue, best sellers, low stock, and the assistant's speed and token use.

| Menu | Owner dashboard (sample orders) |
|---|---|
| ![Menu page](docs/menu.png) | ![Owner dashboard](docs/dashboard.png) |

The menu, cart and checkout work without an AI key.

## How it works

```mermaid
flowchart LR
    Customer --> UI[Streamlit pages]
    UI --> Agent[LangChain agent]
    UI --> Store
    Agent --> LLM[Gemini / Groq / Azure OpenAI]
    Agent -->|search menu, read-only SQL, cart| Store
    Agent -->|search documents| KB[Chroma index of the PDFs]
    Store -->|read-only| Catalogue[(piadineria.db)]
    Store --> Orders[(runtime/orders.db)]
```

| Path | Purpose |
|---|---|
| `app.py`, `views/` | Navigation and pages |
| `piada/agent.py` | System prompt, tools and streaming |
| `piada/store.py` | Menu, carts, orders and the read-only SQL sandbox |
| `piada/knowledge.py` | Semantic search over `documents/` |
| `piada/analytics.py` | Figures for the owner dashboard |
| `evals/` | Quality measurements for the assistant and document search |
| `tests/` | Tests, including the agent loop with a scripted model |
| `.github/workflows/` | Automatic tests on every push, and evaluation on demand |

## How well it works

**The assistant** is tested on 47 conversations: menu facts, diets and allergies, analytics,
documents, cart changes, misuse and other languages. The checks are exact, not judged by another
AI: the facts in the reply, the tools used, and the cart at the end.

<!-- agent-results:start -->
Not measured yet. `python -m evals.run` fills in this section.
<!-- agent-results:end -->

**Document search** is measured on 24 customer questions. Searching short overlapping passages
instead of whole pages puts the right page first more often:

| Index | Hit@1 | Hit@3 | MRR |
|---|---|---|---|
| Whole pages (baseline) | 46% | 88% | 0.68 |
| Passages (current) | 62% | 88% | 0.77 |

The question set is small and was also used to choose between the two, so treat the gain as
indicative. Search still struggles with synonyms, such as "recipe book" for "cookbook".

```bash
python -m evals.retrieval        # document search, no API key needed
python -m evals.run              # assistant, needs an API key
python -m evals.run --resume     # continue after hitting a rate limit
```

## Design decisions

- **The model can't change data it shouldn't.** Its SQL runs on a temporary in-memory copy of
  the menu, limited to `SELECT`, with a time limit and no supplier data.
- **The model can't set prices.** Cart tools accept a dish and a quantity; the price always
  comes from the catalogue.
- **The model can't place orders.** Only the customer can, on the Cart page.
- **No overselling.** Stock is checked and the order saved in a single transaction.
- **Any provider.** Changing the model is one line in `.env`.
- **Local embeddings.** Document search needs no API key.
- **Private by default.** The app logs how long replies take and which tools they use, never what
  customers write. The dashboard doesn't show customer names.

## Run it

Requires Python 3.11 or newer.

```bash
git clone https://github.com/Kowshik2384/AI-Restaurant-Assistant.git
cd AI-Restaurant-Assistant
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
streamlit run app.py
```

Add your API key to `.env` to turn on the assistant. The first document question downloads a
small embedding model (about 80 MB).

To see the owner dashboard, set `OWNER_PASSWORD` in `.env`. To fill it with sample orders, run
`python -m scripts.seed_demo_orders` (add `--remove` to delete them).

With Docker:

```bash
docker build -t mammachepiada .
docker run -p 8501:8501 --env-file .env mammachepiada
```

## Test it

```bash
pip install -r requirements-dev.txt
pytest
```

## Notes

- Allergen data is for demonstration and has not been verified by a kitchen.
