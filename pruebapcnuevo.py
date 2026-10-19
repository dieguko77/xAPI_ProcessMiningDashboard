import streamlit as st
import pandas as pd
import numpy as np

# Configuración básica de la página
st.set_page_config(page_title="Prueba Streamlit", page_icon="🧪", layout="centered")

# Título principal
st.title("🧪 Prueba de funcionamiento de Streamlit")
st.markdown("---")

# Mensaje de éxito
st.success("¡Si estás viendo esta pantalla, Streamlit está perfectamente instalado y funcionando en tu nuevo PC!")

# Sección interactiva
st.subheader("1. Prueba de interactividad")
nombre = st.text_input("Escribe tu nombre:")
if nombre:
    st.write(f"Hola, **{nombre}**! La interfaz responde correctamente.")

# Prueba de carga de datos (sin dependencias externas)
st.subheader("2. Prueba de carga de datos locales")
st.write("Generando un dataframe aleatorio con Pandas para comprobar que no hay cuellos de botella locales...")

# Botón para generar datos
if st.button("Generar Gráfico de Prueba"):
    # Generamos datos aleatorios en el momento
    df_prueba = pd.DataFrame(
        np.random.randn(20, 3),
        columns=['Designer', 'Blocks', 'Testing']
    )
    
    # Mostramos los datos y un gráfico integrado de Streamlit
    st.dataframe(df_prueba.head())
    st.line_chart(df_prueba)
    st.balloons()