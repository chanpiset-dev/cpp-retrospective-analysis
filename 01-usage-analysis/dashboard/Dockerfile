FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATA_SOURCE=bigquery

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY .streamlit ./.streamlit
COPY app.py data_logic.py data_source.py ./

RUN useradd --create-home appuser
USER appuser

# Cloud Run は PORT（通常 8080）を渡す
CMD ["sh", "-c", "exec streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-8080} --server.headless=true --browser.gatherUsageStats=false"]
