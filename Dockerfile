FROM python:3.11-slim

# PyAudio / microphone (host still needs audio device mapping for voice)
RUN apt-get update && apt-get install -y --no-install-recommends \
    portaudio19-dev gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV FRIDAY_HOST=0.0.0.0
ENV FRIDAY_PORT=5001

EXPOSE 5001

CMD ["python", "app.py"]
