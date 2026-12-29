FROM python:3.11-slim

RUN useradd --create-home app
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=app . .
RUN mkdir -p runtime && chown app /app runtime
USER app

# Download the embedding model now, so the first question is answered quickly.
RUN python -c "from restaurant.session import get_knowledge_base; get_knowledge_base()"

EXPOSE 8501
HEALTHCHECK --interval=5s --start-period=20s CMD \
    python -c "from urllib.request import urlopen; urlopen('http://localhost:8501/_stcore/health')"
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.headless=true"]
