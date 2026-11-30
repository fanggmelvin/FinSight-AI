FROM python:3.14-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FINSIGHT_LIVE_AI=0

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 finsight

COPY app.py .
COPY finsight/ finsight/
COPY demo_data/ demo_data/
COPY skills/ skills/
COPY .streamlit/config.toml .streamlit/config.toml

USER finsight
EXPOSE 8501
CMD ["python", "-m", "streamlit", "run", "app.py", "--server.headless=true", "--server.address=0.0.0.0", "--server.port=8501", "--browser.gatherUsageStats=false"]
