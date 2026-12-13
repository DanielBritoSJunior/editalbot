# EditalBot: front (Next.js) + API (FastAPI) num container só.
# Roda no Render, no Hugging Face Spaces ou em qualquer lugar com Docker:
#   docker build -t editalbot .
#   docker run -p 7860:7860 --env-file backend/.env editalbot

# ---------- Etapa 1: compilar o front como páginas estáticas ----------
FROM node:22-slim AS front
WORKDIR /front
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build:estatico

# ---------- Etapa 2: a API em Python, servindo também o front ----------
FROM python:3.12-slim

# Usuário sem privilégios de administrador (boa prática; o Hugging Face exige o id 1000)
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    STATIC_DIR=/home/user/app/static \
    CHROMA_DIR=/home/user/app/chroma_db \
    DATA_DIR=/home/user/app/data
WORKDIR /home/user/app

# Dependências primeiro: se só o código mudar, o Docker reaproveita esta camada
COPY --chown=user backend/requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

COPY --chown=user backend/app ./app
COPY --chown=user backend/data ./data
COPY --chown=user --from=front /front/out ./static

# A porta vem da variável PORT (o Render define a dele); sem ela, usa 7860
EXPOSE 7860
CMD ["sh", "-c", "uvicorn app.servidor:servidor --host 0.0.0.0 --port ${PORT:-7860}"]
