import streamlit as st
import pandas as pd
from sqlalchemy import create_engine
import pm4py
from pm4py.visualization.dfg import visualizer as dfg_visualizer
import graphviz
from scipy import stats
import matplotlib.pyplot as plt
import seaborn as sns
import json
import os
from datetime import datetime

# ============================================================
# CONFIGURACIÓN E INICIO
# ============================================================
st.set_page_config(
    page_title="TFM | Analítica MIT App Inventor",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)

with st.sidebar:
    # Si tienes el logo de la UCA guardado, puedes cambiar la URL por "logo_uca.png"
    st.image("logo.jpg", use_container_width=True)
    st.title("⚙️ EPM Dashboard")
    st.markdown("---")
    st.markdown("Autor: Diego Gómez Ramírez")
    st.markdown("Máster en Investigación en Ingeniería de Sistemas y de la Computación")
    st.markdown("Tutores: Juan Antonio Caballero y Rubén Baena")
    st.markdown("---")
    st.info("💡 Objetivo: Análisis del comportamiento de usuarios en MIT App Inventor mediante técnicas de Educational Process Mining.")

    st.markdown("---")
    # PUNTO 1: INTERRUPTOR PARA NEONDB
    st.subheader("Opciones de Base de Datos")
    usar_bd_real = st.checkbox(
        "🌐 Forzar conexión a PostgreSQL (Neon)", 
        value=False, 
        help="Desactívalo para usar el guardado local ultra-rápido y evitar consultas redundantes."
    )

@st.cache_resource
def init_connection():
    URI = (
        "postgresql://neondb_owner:npg_Ovsjdyw9xr3e@"
        "ep-silent-meadow-anssrw12.c-6.us-east-1.aws.neon.tech/"
        "neondb?sslmode=require"
    )
    return create_engine(URI)

engine = init_connection()

st.title("Análisis del Comportamiento en MIT App Inventor mediante Process Mining")

tab1, tab2, tab3, tab4 = st.tabs([
    "📥 1. Ingesta y Limpieza", 
    "🕸️ 2. Descubrimiento (DFG)", 
    "⏱️ 3. Rendimiento y Cuellos de Botella",
    "📊 4. Visualizaciones"
])

# ============================================================
# FUNCIONES DE CARGA Y GUARDADO TEMPORAL (PUNTO 1)
# ============================================================
@st.cache_data
def cargar_datos_neondb(conectar_bd):
    archivo_backup = "backup_temporal_xapi.csv"
    df = pd.DataFrame()
    
    if conectar_bd:
        try:
            st.info("Conectando a la base de datos PostgreSQL en Neon...")
            query = """
                SELECT a.time AS timestamp, a.name AS verb,
                       a.workspace AS workspace_raw,
                       u.iduser AS original_actor_id, u.education,
                       e.type AS object_type,
                       p.name AS project_raw
                FROM action a
                JOIN "user" u ON a.user_iduser = u.iduser
                JOIN element e ON a.element_idelement = e.idelement
                JOIN screen s ON e.screen_idscreen = s.idscreen
                JOIN project p ON s.project_idproject = p.idproject
            """
            df = pd.read_sql(query, engine)
            df = df.loc[:, ~df.columns.duplicated()].copy()
            
            # EL GUARDADO TEMPORAL: Hace una copia exacta en local
            df.to_csv(archivo_backup, index=False)
            st.success("✅ Conexión exitosa. Base de datos descargada y guardado temporal actualizado.")
            
        except Exception as e:
            # SI FALLA LA CONEXIÓN
            st.error(f"❌ Error al conectar con Neon. Rescatando el último guardado temporal...")
            if os.path.exists(archivo_backup):
                df = pd.read_csv(archivo_backup)
            else:
                st.error("Error crítico: No hay conexión y tampoco existe un backup local.")
    else:
        # LECTURA LOCAL RÁPIDA
        if os.path.exists(archivo_backup):
            df = pd.read_csv(archivo_backup)
            fecha_mod = datetime.fromtimestamp(os.path.getmtime(archivo_backup)).strftime('%d/%m/%Y %H:%M')
            st.toast(f"⚡ Cargando datos locales instantáneos (Último guardado: {fecha_mod})")
        else:
            st.warning("No se encontró backup local. Forzando conexión a la BD por primera vez...")
            return cargar_datos_neondb(conectar_bd=True)
            
    return df

# ============================================================
# TAB 1 - INGESTA Y PREPROCESADO
# ============================================================
# ============================================================
# TAB 1 - INGESTA, LIMPIEZA Y ESTRUCTURACIÓN
# ============================================================
with tab1:
    st.header("Módulo 1: Ingesta, Limpieza y Estructuración")
    st.info(
        "RF-PRE-01 a RF-PRE-04: ingesta, anonimización, filtrado "
        "de ruido, agrupamiento de sesiones y segmentación."
    )

    fuente_datos = st.radio(
        "Selecciona la fuente de datos:",
        ("Base de datos MIT App Inventor (NeonDB)", "Cargar archivo externo (xAPI)"),
        horizontal=True
    )
    
    st.divider()
    df_raw = pd.DataFrame()

    try:
        # BIFURCACIÓN A: CONEXIÓN A NEONDB CON BACKUP
        if fuente_datos == "Base de datos MIT App Inventor (NeonDB)":
            st.session_state["modo_generico"] = False
            
            df_raw = cargar_datos_neondb(conectar_bd=usar_bd_real)
            
            if not df_raw.empty:
                df_raw["Case ID"] = "USR_" + df_raw["original_actor_id"].astype(str).str.zfill(2)
                df_raw["Activity"] = ("[" + df_raw["object_type"].astype(str) + "] " + df_raw["verb"].astype(str)).str.strip()
                df_raw["workspace_raw"] = df_raw["workspace_raw"].astype(str).str.strip()
                
                def normalizar_proyecto(nombre):
                    nombre = str(nombre).lower().strip()
                    if any(palabra in nombre for palabra in ["hola", "hello", "primer", "1", "app"]):
                        return "P1: Hola Mundo"
                    elif "latigo" in nombre or "látigo" in nombre:
                        return "P2: El Látigo"
                    else:
                        return "P3: Tercer Proyecto"
                        
                df_raw["project_name"] = df_raw["project_raw"].apply(normalizar_proyecto)

        # BIFURCACIÓN B: CARGA DE ARCHIVO EXTERNO (EL WIZARD)
        else:
            archivo_subido = st.file_uploader("Sube tu log de eventos (.csv o .json)", type=["csv", "json"])
            
            if archivo_subido is not None:
                with st.spinner("Leyendo archivo..."):
                    # 1. Leemos el archivo dinámicamente según su extensión
                    if archivo_subido.name.endswith('.csv'):
                        df_externo = pd.read_csv(archivo_subido)
                    else:
                        data = json.load(archivo_subido)
                        df_externo = pd.json_normalize(data)
                        
                    columnas = df_externo.columns.tolist()

                # 2. EL WIZARD DE MAPEO
                st.info("🪄 **Wizard de Configuración:** Hemos detectado las columnas de tu archivo. Por favor, mapea los tres campos obligatorios para la Minería de Procesos:")
                
                col_w1, col_w2, col_w3 = st.columns(3)
                with col_w1:
                    col_user = st.selectbox("👤 Identificador de Usuario (Case ID)", columnas, index=0)
                with col_w2:
                    col_act = st.selectbox("🎯 Actividad o Verbo", columnas, index=1 if len(columnas) > 1 else 0)
                with col_w3:
                    col_time = st.selectbox("⏱️ Marca de Tiempo (Timestamp)", columnas, index=2 if len(columnas) > 2 else 0)

                # Opcional: Permitirle elegir una columna extra para hacer comparativas
                col_extra = st.selectbox("📊 (Opcional) Columna de agrupación para análisis comparativo:", ["Ninguna"] + columnas)

                # 3. CONVERSIÓN AL ESTÁNDAR INTERNO
                df_raw = df_externo.copy()
                df_raw["Case ID"] = df_raw[col_user].astype(str)
                df_raw["Activity"] = df_raw[col_act].astype(str)
                df_raw["timestamp"] = df_raw[col_time]
                
                # Inyectamos variables "dummy" para mantener compatibilidad interna
                df_raw["workspace_raw"] = "Genérico"
                df_raw["project_name"] = "Dataset Externo"
                df_raw["original_actor_id"] = df_raw["Case ID"]
                
                if col_extra != "Ninguna":
                    df_raw["education"] = df_raw[col_extra].astype(str)
                    st.session_state["col_agrupacion_generica"] = col_extra
                else:
                    df_raw["education"] = "Sin Categoría"
                    st.session_state["col_agrupacion_generica"] = None
                
                # ACTIVAMOS LA BANDERA DEL MODO GENÉRICO
                st.session_state["modo_generico"] = True

        # --- PIPELINE COMÚN DE LIMPIEZA (Se ejecuta si hay datos) ---
        if not df_raw.empty:
            with st.spinner("Aplicando limpieza y segmentación global..."):
                
                try:
                    df_raw["timestamp"] = pd.to_datetime(df_raw["timestamp"], unit="ms")
                except (ValueError, TypeError):
                    df_raw["timestamp"] = pd.to_datetime(df_raw["timestamp"], errors="coerce")

                df_raw = df_raw.dropna(subset=["timestamp"])
                df_raw = df_raw.sort_values(["Case ID", "timestamp"]).reset_index(drop=True)

                total_crudo = len(df_raw)

                # Filtrado de ruido
                df_raw["time_diff_sec"] = df_raw.groupby("Case ID")["timestamp"].diff().dt.total_seconds()
                actividad_anterior = df_raw.groupby("Case ID")["Activity"].shift(1)
                es_ruido = ((df_raw["Activity"] == actividad_anterior) & (df_raw["time_diff_sec"] <= 1))

                df_clean = df_raw[~es_ruido].copy()
                df_clean.drop(columns="time_diff_sec", inplace=True)
                ruido_eliminado = total_crudo - len(df_clean)

                # Sesiones
                df_clean["time_diff_sec"] = df_clean.groupby("Case ID")["timestamp"].diff().dt.total_seconds()
                nueva_sesion = ((df_clean["time_diff_sec"] > 1800) | df_clean["time_diff_sec"].isna())
                df_clean["session_num"] = nueva_sesion.groupby(df_clean["Case ID"]).cumsum()
                df_clean["Case ID"] = df_clean["Case ID"] + "_S" + df_clean["session_num"].astype(str)

                total_limpio = len(df_clean)
                total_sesiones = df_clean["Case ID"].nunique()
                total_usuarios = df_clean["original_actor_id"].nunique()

                st.success("Pipeline de preprocesamiento ejecutado correctamente.")

# --- MÉTRICAS GLOBALES (Se muestran en ambos modos) ---
                c1, c2, c3, c4, c5 = st.columns(5)
                c1.metric("Trazas en crudo", total_crudo)
                c2.metric("Ruido filtrado (1s)", f"-{ruido_eliminado}" if ruido_eliminado > 0 else "0")
                c3.metric("Eventos útiles", total_limpio)
                c4.metric("Usuarios únicos", total_usuarios)
                c5.metric("Sesiones (Casos)", total_sesiones)

                # ============================================================
                # BLINDAJE DE COLUMNAS (Evita KeyError en el resto de pestañas)
                # ============================================================
                df_clean["Workspace"] = df_clean["workspace_raw"].astype(str).str.strip()
                df_clean["education"] = df_clean["education"].astype(str).str.strip()

                # Guardamos SIEMPRE df_clean para que las Pestañas 2 y 3 funcionen en cualquier modo
                st.session_state["df_clean"] = df_clean

                # ============================================================
                # VISTA CONDICIONAL: MIT APP INVENTOR VS MODO GENÉRICO
                # ============================================================
                if not st.session_state.get("modo_generico", False):
                    # --- SEGMENTACIÓN ESPACIOS DE TRABAJO ---
                    st.divider()
                    st.subheader("Segmentación de Trazas (RF-PRE-04)")

                    df_designer = df_clean[df_clean["Workspace"].str.contains("Designer", case=False, na=False)].copy()
                    df_blocks = df_clean[df_clean["Workspace"].str.contains("Block", case=False, na=False)].copy()

                    c1, c2 = st.columns(2)
                    c1.metric("📐 Espacio: Designer", f"{len(df_designer)} eventos", f"{df_designer['Case ID'].nunique()} sesiones")
                    c2.metric("🧩 Espacio: Blocks", f"{len(df_blocks)} eventos", f"{df_blocks['Case ID'].nunique()} sesiones")

                    # --- MÉTRICAS DE PROYECTOS ---
                    st.divider()
                    st.subheader("Distribución por Proyectos")
                    proyectos_counts = df_clean.groupby("project_name").agg(
                        Eventos=("Activity", "count"),
                        Sesiones=("Case ID", "nunique")
                    ).reset_index()
                    
                    cols_proj = st.columns(len(proyectos_counts))
                    for i, row in proyectos_counts.iterrows():
                        cols_proj[i].metric(f"📁 {row['project_name']}", f"{row['Eventos']} eventos", f"{row['Sesiones']} sesiones")

                    # --- COHORTES ---
                    st.divider()
                    st.subheader("Distribución por Nivel Educativo")

                    df_high_school = df_clean[df_clean["education"] == "High school degree"].copy()
                    df_university = df_clean[df_clean["education"] == "University degree"].copy()
                    df_other_education = df_clean[~df_clean["education"].isin(["High school degree", "University degree"])].copy()

                    hs_sesiones = df_high_school["Case ID"].nunique()
                    uni_sesiones = df_university["Case ID"].nunique()
                    other_sesiones = df_other_education["Case ID"].nunique()

                    c1, c2, c3 = st.columns(3)
                    c1.metric("🎓 High School", f"{len(df_high_school)} eventos", f"{hs_sesiones} sesiones")
                    c2.metric("🏛️ University", f"{len(df_university)} eventos", f"{uni_sesiones} sesiones")
                    c3.metric("📚 Otras", f"{len(df_other_education)} eventos", f"{other_sesiones} sesiones")

                    # Guardamos los df específicos de App Inventor en session_state
                    st.session_state["df_designer"] = df_designer
                    st.session_state["df_blocks"] = df_blocks
                    st.session_state["df_high_school"] = df_high_school
                    st.session_state["df_university"] = df_university
                    st.session_state["df_other_education"] = df_other_education

                else:
                    # --- VISTA EXCLUSIVA DEL MODO GENÉRICO ---
                    st.divider()
                    st.subheader("📋 Vista Previa del Log Estandarizado")
                    st.write("Así han quedado estructuradas tus columnas tras pasar por el Wizard y el filtrado de sesiones:")
                    st.dataframe(
                        df_clean[["Case ID", "Activity", "timestamp", "education"]].head(10),
                        use_container_width=True
                    )

    except Exception as e:
        st.error(f"Error crítico en el pipeline de datos: {e}")
# ============================================================
# TAB 2 - DFG (Process Mining)
# ============================================================
with tab2:
    st.header("Módulo 2: Descubrimiento de Procesos (DFG)")

    if "df_clean" not in st.session_state:
        st.warning("⚠️ Debes completar la ingesta de datos en la Pestaña 1.")
    else:
        st.info("Generación de Directly-Follows Graphs mediante PM4Py.")

        st.sidebar.markdown("---")
        st.sidebar.subheader("Filtros de Minería")

        # Sliders visuales del 0 al 100 con el símbolo %
        slider_acts_val = st.sidebar.slider("Frecuencia mínima de Actividades", 0, 100, 20, 5, format="%d%%")
        slider_paths_val = st.sidebar.slider("Frecuencia mínima de Transiciones", 0, 100, 20, 5, format="%d%%")
        
        # Conversión interna a decimal (0.0 a 1.0) para que PM4Py no dé error al filtrar
        slider_acts = slider_acts_val / 100.0
        slider_paths = slider_paths_val / 100.0
        
        tipo_grafo = st.sidebar.radio(
            "Métrica del Grafo", 
            ["Frecuencias (Volumen)", "Rendimiento (Tiempos medios)", "Rendimiento (Tiempo total acumulado)"]
        )

        # --- NUEVO: Selector Maestro de Comparativa ---
        st.sidebar.markdown("---")
        st.sidebar.subheader("Modo de Análisis")
        modo_comparativa = st.sidebar.selectbox(
            "Agrupar y comparar por:",
            ["Cohorte (High School vs University)", "Proyecto de App Inventor"]
        )

        def generar_grafo_dfg(df_log):
            if df_log.empty:
                return None
            df_log = df_log[["Case ID", "Activity", "timestamp"]].copy()
            df_log = pm4py.format_dataframe(df_log, case_id="Case ID", activity_key="Activity", timestamp_key="timestamp")

            dfg_freq, start_freq, end_freq = pm4py.discover_dfg(df_log)
            
            if tipo_grafo == "Frecuencias (Volumen)":
                dfg_valores, start_valores, end_valores = dfg_freq, start_freq, end_freq
                variante_vis = dfg_visualizer.Variants.FREQUENCY
            else:
                dfg_perf, start_perf, end_perf = pm4py.discover_performance_dfg(df_log)
                variante_vis = dfg_visualizer.Variants.PERFORMANCE
                
                if tipo_grafo == "Rendimiento (Tiempos medios)":
                    dfg_valores, start_valores, end_valores = dfg_perf, start_perf, end_perf
                else: 
                    def extraer_media(valor):
                        return valor.get('mean', 0) if isinstance(valor, dict) else valor

                    dfg_valores = {k: extraer_media(dfg_perf.get(k, 0)) * dfg_freq.get(k, 0) for k in dfg_freq.keys()}
                    start_valores = {k: extraer_media(start_perf.get(k, 0)) * start_freq.get(k, 0) for k in start_freq.keys()}
                    end_valores = {k: extraer_media(end_perf.get(k, 0)) * end_freq.get(k, 0) for k in end_freq.keys()}

            if not dfg_freq:
                return None

            actividad_freq = {}
            for (a, b), freq in dfg_freq.items():
                actividad_freq[a] = actividad_freq.get(a, 0) + freq
                actividad_freq[b] = actividad_freq.get(b, 0) + freq

            max_act = max(actividad_freq.values()) if actividad_freq else 0
            umbral_act = max_act * slider_acts
            actividades_validas = {a for a, f in actividad_freq.items() if f >= umbral_act}

            max_path = max(dfg_freq.values()) if dfg_freq else 0
            umbral_path = max_path * slider_paths

            dfg_filtrado = {
                (a, b): dfg_valores.get((a, b), 0)
                for (a, b), f in dfg_freq.items()
                if a in actividades_validas and b in actividades_validas and f >= umbral_path
            }

            if not dfg_filtrado:
                return None

            nodos_supervivientes = set([arco[0] for arco in dfg_filtrado.keys()] + [arco[1] for arco in dfg_filtrado.keys()])
            start_filtrado = {a: start_valores.get(a, 0) for a in start_freq if a in nodos_supervivientes}
            end_filtrado = {a: end_valores.get(a, 0) for a in end_freq if a in nodos_supervivientes}

            return dfg_visualizer.apply(
                dfg_filtrado,
                parameters={
                    variante_vis.value.Parameters.FORMAT: "png",
                    variante_vis.value.Parameters.START_ACTIVITIES: start_filtrado,
                    variante_vis.value.Parameters.END_ACTIVITIES: end_filtrado
                },
                variant=variante_vis
            )

        # --- LÓGICA DE RENDERIZADO DINÁMICO SEGÚN LA SELECCIÓN ---
        df_base = st.session_state["df_clean"]

        if modo_comparativa == "Cohorte (High School vs University)":
            c1, c2 = st.columns(2)
            with c1:
                st.subheader("🎓 High School")
                with st.spinner("Generando DFG..."):
                    df_hs = df_base[df_base['education'] == 'High school degree']
                    grafo_hs = generar_grafo_dfg(df_hs)
                    if grafo_hs: 
                        # SOLUCIÓN PUNTO 3: Forzamos la imagen estática para evitar desvíos
                        st.image(grafo_hs.pipe(format='png'), use_container_width=True)
                    else: 
                        st.warning("No hay datos suficientes.")

            with c2:
                st.subheader("🏛️ University")
                with st.spinner("Generando DFG..."):
                    df_uni = df_base[df_base['education'] == 'University degree']
                    grafo_uni = generar_grafo_dfg(df_uni)
                    if grafo_uni: 
                        st.image(grafo_uni.pipe(format='png'), use_container_width=True)
                    else: 
                        st.warning("No hay datos suficientes.")

        elif modo_comparativa == "Proyecto de App Inventor":
            proyectos = sorted(df_base["project_name"].unique())
            proyectos_sel = st.multiselect("Proyectos a visualizar:", proyectos, default=proyectos)
            
            if proyectos_sel:
                columnas = st.columns(len(proyectos_sel))
                for i, nombre_proyecto in enumerate(proyectos_sel):
                    with columnas[i]:
                        st.subheader(f"📁 {nombre_proyecto}")
                        with st.spinner(f"Generando {nombre_proyecto}..."):
                            df_proj = df_base[df_base['project_name'] == nombre_proyecto]
                            grafo_proj = generar_grafo_dfg(df_proj)
                            if grafo_proj: 
                                st.image(grafo_proj.pipe(format='png'), use_container_width=True)
                            else: 
                                st.warning("No hay datos suficientes.")
# ============================================================
# TAB 3 - SOJOURN TIMES Y ESTADÍSTICA
# ============================================================

# ============================================================
# TAB 3 - RENDIMIENTO Y ESTADÍSTICA (PUNTO 4 APLICADO)
# ============================================================
with tab3:
    st.header("⏱️ Módulo 3: Análisis de Rendimiento y Estadística")
    
    if "df_clean" not in st.session_state:
        st.warning("⚠️ Debes completar la ingesta de datos en la Pestaña 1.")
    else:
        st.info("Identificación de cuellos de botella estructurales (PM4Py) y validación de hipótesis (SciPy).")
        
        # 1. Recuperamos datos y calculamos Sojourn Times base (Necesario para el bloque estadístico 2)
        df_stats = st.session_state["df_clean"].copy()
        df_stats['Sojourn_Time_sec'] = df_stats.groupby('Case ID')['timestamp'].diff(-1).dt.total_seconds().abs()
        df_stats = df_stats.dropna(subset=['Sojourn_Time_sec'])
        df_stats = df_stats[df_stats['Sojourn_Time_sec'] < 900] # Filtro de pausas > 15 min

        # --- NUEVO: PUNTO 4 - LEADERBOARD DE CUELLOS DE BOTELLA (PM4PY CORE) ---
        st.subheader("1. Leaderboard: Top 5 Cuellos de Botella (Transiciones Lentas)")
        st.write("Identificación exacta de las 'flechas rojas' del grafo calculadas directamente desde el modelo de PM4Py.")
        
        # Slider para evitar que un alumno aislado distorsione el análisis
        min_freq = st.slider(
            "Frecuencia mínima de la transición", 
            min_value=1, max_value=50, value=5,
            help="Descarta transiciones atípicas. Si un paso solo ocurrió 1 vez y tardó 5 horas, es una anomalía, no un cuello de botella estructural."
        )
        
        with st.spinner("Calculando matrices de rendimiento algorítmico..."):
            # Formateamos para PM4Py
            df_log = pm4py.format_dataframe(st.session_state["df_clean"].copy(), case_id="Case ID", activity_key="Activity", timestamp_key="timestamp")
            
            # Descubrimos las matrices reales del grafo
            dfg_freq, _, _ = pm4py.discover_dfg(df_log)
            dfg_perf, _, _ = pm4py.discover_performance_dfg(df_log)
            
            datos_cuellos = []
            
            for arco, metricas in dfg_perf.items():
                frecuencia = dfg_freq.get(arco, 0)
                
                # Solo analizamos si la transición es estadísticamente relevante
                if frecuencia >= min_freq:
                    origen, destino = arco
                    tiempo_medio_segundos = metricas.get('mean', 0)
                    tiempo_mediano_segundos = metricas.get('median', 0)
                    
                    datos_cuellos.append({
                        "Transición": f"{origen} ➔ {destino}",
                        "Frecuencia": frecuencia,
                        "Tiempo_Medio_sec": tiempo_medio_segundos,
                        "Tiempo_Mediano_sec": tiempo_mediano_segundos
                    })
            
            if datos_cuellos:
                df_cuellos = pd.DataFrame(datos_cuellos)
                
                # Ordenamos por tiempo medio descendente y nos quedamos los 5 peores
                df_cuellos = df_cuellos.sort_values(by="Tiempo_Medio_sec", ascending=False).head(5).reset_index(drop=True)
                df_cuellos.index = df_cuellos.index + 1 # Empezar en 1
                
                # Función para formatear el tiempo bonito (ej. 02m 15s)
                def formatear_tiempo(segundos):
                    m, s = divmod(int(segundos), 60)
                    h, m = divmod(m, 60)
                    if h > 0: return f"{h:02d}h {m:02d}m {s:02d}s"
                    elif m > 0: return f"{m:02d}m {s:02d}s"
                    else: return f"{s:02d}s"
                
                df_cuellos["Tiempo Medio"] = df_cuellos["Tiempo_Medio_sec"].apply(formatear_tiempo)
                df_cuellos["Tiempo Mediano"] = df_cuellos["Tiempo_Mediano_sec"].apply(formatear_tiempo)
                
                # Preparamos las columnas para la tabla
                leaderboard_display = df_cuellos[["Transición", "Tiempo Medio", "Tiempo Mediano", "Frecuencia"]]
                
                # Layout en dos columnas: Tabla a la izquierda, Gráfico a la derecha
                c1, c2 = st.columns([1.2, 1])
                
                with c1:
                    st.dataframe(leaderboard_display, use_container_width=True)
                    
                with c2:
                    fig, ax = plt.subplots(figsize=(6, 3))
                    # Invertimos para que la transición más lenta salga arriba del todo en el gráfico
                    top_5_chart = df_cuellos.iloc[::-1] 
                    sns.barplot(data=top_5_chart, x="Tiempo_Medio_sec", y="Transición", palette="Reds", ax=ax)
                    ax.set_xlabel("Tiempo Medio (Segundos)")
                    ax.set_ylabel("")
                    st.pyplot(fig)
            else:
                st.success("No se han encontrado cuellos de botella con la frecuencia mínima seleccionada.")

        st.divider()

        # --- 2. ANÁLISIS ESTADÍSTICO (SciPy - Intacto de tu versión original) ---
        st.subheader("2. Análisis Estadístico y Contraste de Hipótesis")
        
        variable_contraste = st.selectbox(
            "Selecciona la dimensión de análisis para el contraste:",
            ("Cohorte Formativa (High School vs University)", "Espacio de Trabajo (Designer vs Blocks)")
        )
        
        if variable_contraste == "Cohorte Formativa (High School vs University)":
            grupo_A = df_stats[df_stats['education'] == 'High school degree']['Sojourn_Time_sec']
            grupo_B = df_stats[df_stats['education'] == 'University degree']['Sojourn_Time_sec']
            label_A, label_B = "High School", "University"
        else:
            grupo_A = df_stats[df_stats['Workspace'].str.contains('Designer', case=False, na=False)]['Sojourn_Time_sec']
            grupo_B = df_stats[df_stats['Workspace'].str.contains('Block', case=False, na=False)]['Sojourn_Time_sec']
            label_A, label_B = "Designer", "Blocks"
            
        col_st1, col_st2 = st.columns(2)
        col_st1.metric(f"Mediana tiempo ({label_A})", f"{grupo_A.median():.2f} s")
        col_st2.metric(f"Mediana tiempo ({label_B})", f"{grupo_B.median():.2f} s")
        
        if len(grupo_A) > 10 and len(grupo_B) > 10:
            with st.spinner("Calculando test estadísticos..."):
                stat_shapiro_A, p_shapiro_A = stats.shapiro(grupo_A.sample(min(len(grupo_A), 5000)))
                stat_shapiro_B, p_shapiro_B = stats.shapiro(grupo_B.sample(min(len(grupo_B), 5000)))
                
                is_normal = (p_shapiro_A > 0.05) and (p_shapiro_B > 0.05)
                
                if is_normal:
                    test_name = "T-Student (Paramétrico)"
                    stat_test, p_test = stats.ttest_ind(grupo_A, grupo_B, equal_var=False)
                else:
                    test_name = "Mann-Whitney U (No Paramétrico)"
                    stat_test, p_test = stats.mannwhitneyu(grupo_A, grupo_B, alternative='two-sided')
                
                st.markdown(f"**Verificación de Supuestos (Shapiro-Wilk):** Los datos **{'SÍ' if is_normal else 'NO'}** siguen una distribución normal.")
                st.markdown(f"**Prueba Seleccionada:** {test_name}")
                st.markdown(f"**P-Valor resultante:** `{p_test:.5f}`")
                
                if p_test < 0.05:
                    st.success(f"**Conclusión (α=0.05):** Se RECHAZA la Hipótesis Nula. Existen diferencias **estadísticamente significativas** en los tiempos de permanencia entre '{label_A}' y '{label_B}'.")
                else:
                    st.info(f"**Conclusión (α=0.05):** Se MANTIENE la Hipótesis Nula. **No** hay diferencias estadísticas significativas en los tiempos de permanencia entre '{label_A}' y '{label_B}'.")
        else:
            st.warning("No hay suficientes datos para ejecutar los test estadísticos.")
# ============================================================
# TAB 4 - VISUALIZACIONES PARA LA MEMORIA
# ============================================================

# ============================================================
# TAB 4 - EXPORTACIÓN DE GRÁFICOS (TFM)
# ============================================================
with tab4:
    st.header("Módulo 4: Exportación de Gráficos (TFM)")
    st.info("Gráficos con formato académico. Haz clic derecho sobre ellos y selecciona 'Guardar imagen como...' para insertarlos en tu memoria.")
    
    if "df_clean" not in st.session_state:
        st.warning("⚠️ Debes completar la ingesta de datos en la Pestaña 1.")
    else:
        sns.set_theme(style="whitegrid", context="paper")
        
        df_vis = st.session_state['df_clean'].copy()
        df_vis['Sojourn_Time_sec'] = df_vis.groupby('Case ID')['timestamp'].diff(-1).dt.total_seconds().abs()
        df_vis_time = df_vis[df_vis['Sojourn_Time_sec'] < 900].copy()
        
        # Comprobamos si estamos en modo genérico
        es_generico = st.session_state.get("modo_generico", False)
        
        col_v1, col_v2 = st.columns(2)
        
        with col_v1:
            st.subheader("1. Esfuerzo Cognitivo (Boxplot)")
            st.write("Justificación visual del Test Mann-Whitney (Designer vs Blocks)")
            
            fig1, ax1 = plt.subplots(figsize=(6, 5))
            
            if not es_generico:
                df_ws = df_vis_time[df_vis_time['Workspace'].str.contains('Designer|Block', case=False, na=False)].copy()
                df_ws['Workspace_Norm'] = df_ws['Workspace'].apply(lambda x: 'Designer' if 'designer' in str(x).lower() else 'Blocks')
            else:
                df_ws = pd.DataFrame() # Vacío en modo genérico
                
            if not df_ws.empty:
                sns.boxplot(data=df_ws, x='Workspace_Norm', y='Sojourn_Time_sec', ax=ax1, palette="Set2")
                ax1.set_title("Distribución de Tiempos de Permanencia (Sojourn Times)")
                ax1.set_ylabel("Segundos")
                ax1.set_xlabel("Entorno de Trabajo")
                ax1.set_ylim(0, 100) 
                st.pyplot(fig1)
            else:
                st.info("ℹ️ Gráfico no disponible (requiere entornos Designer/Blocks de App Inventor).")
            
        with col_v2:
            st.subheader("2. Distribución de la Muestra")
            st.write("Volumen de eventos analizados por cohorte")
            
            fig2, ax2 = plt.subplots(figsize=(6, 5))
            
            if not es_generico:
                df_cohort = df_vis[df_vis['education'].isin(['High school degree', 'University degree'])]
            else:
                df_cohort = pd.DataFrame()
                
            if not df_cohort.empty:
                sns.countplot(data=df_cohort, x='education', ax=ax2, palette="Pastel1")
                ax2.set_title("Volumen de Interacciones por Nivel Educativo")
                ax2.set_ylabel("Número de Eventos")
                ax2.set_xlabel("Cohorte")
                st.pyplot(fig2)
            else:
                st.info("ℹ️ Gráfico no disponible (requiere cohortes educativas de App Inventor).")
            
        st.divider()
        
        st.subheader("3. Top 10 Actividades Más Frecuentes")
        st.write("Visión general del comportamiento en la plataforma (Global)")
        
        fig3, ax3 = plt.subplots(figsize=(10, 5))
        top_acts = df_vis['Activity'].value_counts().nlargest(10).reset_index()
        top_acts.columns = ['Activity', 'Count']
        
        sns.barplot(data=top_acts, y='Activity', x='Count', ax=ax3, palette="viridis")
        ax3.set_title("Top 10 Actividades (Global)")
        ax3.set_xlabel("Frecuencia Absoluta (Eventos)")
        ax3.set_ylabel("Actividad / Verbo")
        
        st.pyplot(fig3)
        st.divider()
        
        st.subheader("4. Distribución del Esfuerzo (Espacios de Trabajo)")
        st.write("Proporción del volumen de interacciones según el entorno")
        
        fig4, ax4 = plt.subplots(figsize=(4, 4)) 
        
        if not es_generico:
            df_pie = df_vis[df_vis['Workspace'].str.contains('Designer|Block', case=False, na=False)].copy()
            df_pie['Workspace_Norm'] = df_pie['Workspace'].apply(lambda x: 'Designer' if 'designer' in str(x).lower() else 'Blocks')
            workspace_counts = df_pie['Workspace_Norm'].value_counts()
        else:
            workspace_counts = pd.Series(dtype=int)
            
        if not workspace_counts.empty and workspace_counts.sum() > 0:
            colores_pastel = sns.color_palette("Set2")[0:2]
            ax4.pie(workspace_counts, labels=workspace_counts.index, autopct='%1.2f%%', 
                    startangle=90, colors=colores_pastel, 
                    wedgeprops={'edgecolor': 'white', 'linewidth': 1.5},
                    textprops={'fontsize': 10}) 
            ax4.set_title("Proporción de Eventos", fontsize=12)
            st.pyplot(fig4, use_container_width=False)
        else:
            st.info("ℹ️ Gráfico de proporciones no disponible para datasets genéricos.")