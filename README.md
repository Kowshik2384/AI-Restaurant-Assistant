# 🌶️ Tadka Tales: AI restaurant assistant

[![Tests](https://github.com/Kowshik2384/AI-Restaurant-Assistant/actions/workflows/tests.yml/badge.svg)](https://github.com/Kowshik2384/AI-Restaurant-Assistant/actions/workflows/tests.yml)

A web app for an Indian restaurant, with an AI agent that recommends dishes, answers questions
about allergens and food safety, and fills the customer's cart. Built with Streamlit and
LangChain. The restaurant is fictional.

**[Try the live demo](https://kowshik2384-ai-restaurant-assistant-app-zhtgd4.streamlit.app)**
(it may take a minute to wake up)

## What it does

- **Assistant:** chat in natural language. The agent searches the menu, reads the
  restaurant's PDFs and updates the cart, streaming its reply as it works.
- **Menu:** search and filter 30 dishes by category, allergen or vegetarian diet.
- **Cart and checkout:** stock is checked when the order is placed. No payment is taken.
- **Owner dashboard:** revenue, best sellers, low stock, and the assistant's speed and token use.

![Home page](docs/home.png)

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
    Store -->|read-only| Catalogue[data/menu.csv]
    Store --> Orders[(runtime/orders.db)]
```

| Path | Purpose |
|---|---|
| `app.py`, `views/` | Navigation and pages |
| `data/menu.csv` | The menu. Edit it in any spreadsheet program |
| `restaurant/agent.py` | System prompt, tools and streaming |
| `restaurant/store.py` | Menu, carts, orders and the read-only SQL sandbox |
| `restaurant/knowledge.py` | Semantic search over `documents/` |
| `restaurant/analytics.py` | Figures for the owner dashboard |
| `evals/` | Quality measurements for the assistant and document search |
| `tests/` | Tests, including the agent loop with a scripted model |
| `.github/workflows/` | Automatic tests on every push, and evaluation on demand |

## How well it works

**The assistant** is tested on 50 conversations: menu facts, diets and allergies, analytics,
documents, cart changes, misuse and Indian languages. The checks are exact, not judged by another
AI: the facts in the reply, its language, the tools used, and the cart at the end.

<!-- agent-results:start -->
Model: `google_genai:gemini-3.5-flash-lite`, 2026-12-29

| Category | Passed |
|---|---|
| Menu | 8/8 |
| Diet | 10/10 |
| Analytics | 6/6 |
| Documents | 7/7 |
| Cart | 9/9 |
| Safety | 7/7 |
| Languages | 2/3 |
| **All** | **49/50 (98%)** |

Median response time 5.7 s, 2,034 tokens per reply.

Not passed:

- `tamil`: reply is missing fssai / iso 22000
<!-- agent-results:end -->

The evaluation has already caught two serious bugs, both in an earlier version with a different
menu:

- **Dangerous allergy advice.** Asked what to avoid with a fish allergy, the assistant often said
  that nothing contained fish: 4 times out of 5 when repeated. The search tool returned only the
  safe dishes, and the model took them for the whole menu. The tool now always names the unsafe
  dishes too, and rejects allergen names it doesn't know instead of treating every dish as safe.
- **Wrong language.** One run seemed to pass 96% of cases, but reading the replies showed ten
  English questions answered in Italian. Nothing was checking the language. With that check
  added, the same run scored 77%.

**Document search** is measured on 24 customer questions. The assistant reads
the top three pages, and searching short overlapping passages finds the right one more often than
searching whole pages:

| Index | Hit@1 | Hit@3 | MRR |
|---|---|---|---|
| Whole pages (baseline) | 62% | 79% | 0.75 |
| Passages (current) | 62% | 88% | 0.75 |

The question set is small, so treat the gain as indicative. Adding keyword search (BM25 with
reciprocal rank fusion) was tried on two sets of documents and dropped, because it ranked the
right page lower on both.

```bash
python -m evals.retrieval        # document search, no API key needed
python -m evals.run              # assistant, needs an API key
python -m evals.run --resume     # continue after hitting a rate limit
```

## Design decisions

- **The model can't change data it shouldn't.** Its SQL runs on a temporary in-memory copy of
  the menu, limited to `SELECT`, with a time limit.
- **The model can't set prices.** Cart tools accept a dish and a quantity; the price always
  comes from the menu.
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
docker build -t tadka-tales .
docker run -p 8501:8501 --env-file .env tadka-tales
```

## Test it

```bash
pip install -r requirements-dev.txt
pytest
```

## Notes

- The restaurant, its documents and its allergen data are made up for this demonstration.
- Photos are from Wikimedia Commons. See [images/CREDITS.md](images/CREDITS.md).
