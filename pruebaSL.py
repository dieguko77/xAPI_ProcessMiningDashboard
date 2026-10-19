import streamlit as st
import os

st.title("Mi TFM - Visualización Local 👋")

# 1. Pon tu ruta completa aquí.
# IMPORTANTE: No borres la letra 'r' que está justo antes de las comillas.
# Cambia 'nombre_de_tu_foto.jpg' por el nombre real y la extensión (.jpg, .png, etc.)
ruta_imagen = r"C:\Users\Usuario\Desktop\DGR\TFM\Process Mining\Codigo\IMG_20251216_000121.jpg"

if os.path.exists(ruta_imagen):
    st.write("¡Imagen encontrada con éxito!")
    st.image(ruta_imagen, caption="Mi imagen local con ruta completa", use_container_width=True)
else:
    st.error(f"Sigo sin encontrar la imagen en esta ruta exacta:\n{ruta_imagen}\n\nComprueba si el nombre o la extensión (.jpg, .png) están escritos exactamente igual.")
    #python -m streamlit run "C:\Users\Usuario\Desktop\DGR\TFM\Process Mining\Codigo\pruebainicial.py"
    #python -m streamlit run "C:\Users\Usuario\Desktop\DGR\TFM\Process Mining\Codigo\prueba1109.py"