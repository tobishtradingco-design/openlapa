FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LAPA_WORKSPACE=/data \
    LAPA_SKILLS_DIR=/app/skills

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY lapa ./lapa
COPY skills ./skills

VOLUME ["/data"]
EXPOSE 8000

CMD ["python", "-m", "lapa", "serve"]
