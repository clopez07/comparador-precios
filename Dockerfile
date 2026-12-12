FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY static ./static
COPY modelo ./modelo
# Descarga el Transformer durante la construcción, no en cada arranque
RUN python -m app.red_neuronal --descargar

RUN useradd -m agente && chown -R agente /app
USER agente
ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
