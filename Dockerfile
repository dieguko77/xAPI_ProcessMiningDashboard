FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Añadimos herramientas de compilación C++ y dependencias de PostgreSQL junto a Graphviz
RUN apt-get update && apt-get install -y \
    graphviz \
    gcc \
    g++ \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
# Actualizamos pip antes de instalar los requisitos para evitar errores de compatibilidad
RUN pip install --no-cache-dir --upgrade pip
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8501

CMD ["streamlit", "run", "app_universal.py", "--server.port=8501", "--server.address=0.0.0.0"]