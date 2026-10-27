# Usamos una versión ligera de Python
FROM python:3.11-slim

# Directorio de trabajo dentro del contenedor
WORKDIR /app

# Instalamos las dependencias del sistema necesarias
# ¡Añadimos graphviz para que pm4py pueda dibujar los diagramas!
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    graphviz \
    && rm -rf /var/lib/apt/lists/*

# Copiamos primero los requirements para aprovechar la caché de Docker
COPY requirements.txt .

# Instalamos las librerías de Python
RUN pip install --no-cache-dir -r requirements.txt

# Copiamos todo tu código al contenedor
COPY . .

# Exponemos el puerto de Streamlit
EXPOSE 8501

# Comando por defecto al arrancar el contenedor
CMD ["streamlit", "run", "porproyectos.py", "--server.port=8501", "--server.address=0.0.0.0"]