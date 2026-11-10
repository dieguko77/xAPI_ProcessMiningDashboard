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

# --- INICIALIZACIÓN DE VARIABLES DE ESTADO ---
if "umbral_segundos" not in st.session_state:
    st.session_state["umbral_segundos"] = 1.0
# ============================================================
# CONFIGURACIÓN E INICIO
# ============================================================
st.set_page_config(
    page_title="EPM Engine | Análisis xAPI",
    page_icon=":material/school:",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- PUNTO 1: INTERRUPTOR MAESTRO EN EL SIDEBAR ---
with st.sidebar:
    st.sidebar.title("EPM Engine", icon=":material/settings:")
    
    # Este es el selector principal que controlará toda la app
    modo_analisis = st.radio(
        "Modo de Operación:",
        ("Caso de Estudio: MIT App Inventor", "Motor Universal (Archivo xAPI)"),
        help="Cambia entre el dashboard del TFM original y el motor de análisis abierto."
    )
    
    st.markdown("---")
    st.markdown("Autor: Diego Gómez Ramírez")
    
    # --- PUNTO 2 Y 4: TEXTOS EXCLUSIVOS Y SELECTOR DE MÓDULOS ---
    if modo_analisis == "Caso de Estudio: MIT App Inventor":
        # Textos e imágenes específicas del TFM
        st.image("logo.jpg", use_container_width=True)
        st.markdown("Máster en Investigación en Ingeniería de Sistemas y de la Computación")
        st.markdown("Tutores: Juan Antonio Caballero y Rubén Baena")
        st.markdown("---")
        
        st.subheader("Opciones de Base de Datos")
        usar_bd_real = st.checkbox(
        ":material/database: Forzar conexión a PostgreSQL (Neon)", 
        value=False, 
        help="Desactívalo para usar el guardado local ultra-rápido.")
                                                                        
        
        # En App Inventor forzamos internamente que todos los módulos estén siempre activos
        activar_mod2 = True
        activar_mod3 = True
        activar_mod4 = True

    else:
        # Textos genéricos para cualquier archivo xAPI
        st.markdown("---")
        
        # Desactivamos variables que no se usan en este modo para evitar errores
        usar_bd_real = False 
        
        # --- PUNTO 4: SELECTOR DE MÓDULOS (Solo en modo genérico) ---
        st.markdown("---")
        st.subheader("Módulos Activos", icon=":material/extension:", help="Selecciona qué partes del pipeline analítico deseas ejecutar para optimizar el rendimiento.")
        st.caption("Activa solo los módulos que tu dataset pueda soportar.")
        activar_mod2 = st.checkbox("Módulo 2: Descubrimiento DFG", value=True)
        activar_mod3 = st.checkbox("Módulo 3: Rendimiento y Estadística", value=True)
        activar_mod4 = st.checkbox("Módulo 4: Visualizaciones", value=True)

@st.cache_resource #URL de conexión a NeonDB (PostgreSQL)
def init_connection():
    URI = (
        "postgresql://neondb_owner:npg_Ovsjdyw9xr3e@"
        "ep-silent-meadow-anssrw12.c-6.us-east-1.aws.neon.tech/" 
        "neondb?sslmode=require"
    )
    return create_engine(URI)

engine = init_connection()

# --- TÍTULO DINÁMICO ---
if modo_analisis == "Caso de Estudio: MIT App Inventor":
    st.title("Análisis del Comportamiento en MIT App Inventor mediante Process Mining")
else:
    st.title("Motor Universal de Minería de Procesos Educativos (xAPI)")

tab1, tab2, tab3, tab4 = st.tabs([
    ":material/download: 1. Ingesta y Limpieza", 
    ":material/account_tree: 2. Descubrimiento (DFG)", 
    ":material/timer: 3. Rendimiento y Cuellos de Botella",
    ":material/bar_chart: 4. Visualizaciones"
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
            st.success("Conexión exitosa. Base de datos descargada y guardado temporal actualizado.", icon=":material/check_circle:")
            
        except Exception as e:
            # SI FALLA LA CONEXIÓN
            st.error(f"Error al conectar con Neon. Rescatando el último guardado temporal...", icon=":material/error:")
            if os.path.exists(archivo_backup):
                df = pd.read_csv(archivo_backup)
            else:
                st.error("Error crítico: No hay conexión y tampoco existe un backup local.")
    else:
        # LECTURA LOCAL RÁPIDA
        if os.path.exists(archivo_backup):
            df = pd.read_csv(archivo_backup)
            fecha_mod = datetime.fromtimestamp(os.path.getmtime(archivo_backup)).strftime('%d/%m/%Y %H:%M')
            st.toast(f" Cargando datos locales instantáneos (Último guardado: {fecha_mod})")
        else:
            st.warning("No se encontró backup local. Forzando conexión a la BD por primera vez...")
            return cargar_datos_neondb(conectar_bd=True)
            
    return df


# ============================================================
# TAB 1 - INGESTA, LIMPIEZA Y ESTRUCTURACIÓN
# ============================================================
with tab1:
    st.header(
    "Módulo 1: Ingesta, Limpieza y Estructuración", 
    icon=":material/download:", 
    help="Requisitos: El archivo debe contener Case ID, Activity y Timestamp. Filtra eventos en intervalos menores a 1 segundo."
)
    
    # Descripciones condicionales
    if modo_analisis == "Caso de Estudio: MIT App Inventor":
        st.info("RF-PRE-01 a RF-PRE-04: ingesta, anonimización, filtrado de ruido, agrupamiento de sesiones y segmentación para el entorno MIT App Inventor.")
    else:
        st.info("El sistema mapeará tu archivo xAPI y aplicará algoritmos heurísticos para limpiar clics repetidos (ruido temporal) y segmentar automáticamente las sesiones de aprendizaje.")
        
    st.divider()
    df_raw = pd.DataFrame()

    try:
        # BIFURCACIÓN A: CONEXIÓN A NEONDB CON BACKUP
        if modo_analisis == "Caso de Estudio: MIT App Inventor":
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
                    if archivo_subido.name.endswith('.csv'):
                        df_externo = pd.read_csv(archivo_subido)
                    else:
                        data = json.load(archivo_subido)
                        df_externo = pd.json_normalize(data)
                        
                    columnas = df_externo.columns.tolist()

                st.info("**Wizard de Configuración:** Hemos detectado las columnas de tu archivo. Por favor, mapea los tres campos obligatorios para la Minería de Procesos:",icon=":material/auto_fix_high:")
                col_w1, col_w2, col_w3 = st.columns(3)
                with col_w1:
                    col_user = st.selectbox(":material/person: Identificador de Usuario (Case ID)", columnas, index=0)
                with col_w2:
                    col_act = st.selectbox(":material/target: Actividad o Verbo", columnas, index=1 if len(columnas) > 1 else 0)
                with col_w3:
                    col_time = st.selectbox(":material/schedule: Marca de Tiempo (Timestamp)", columnas, index=2 if len(columnas) > 2 else 0)

                col_extra = st.selectbox(":material/analytics: (Opcional) Columna de agrupación para análisis comparativo:", ["Ninguna"] + columnas)

                st.markdown("#### :material/filter_alt: Filtro de Limpieza Temporal")

                umbral = st.number_input(
                    "Umbral para considerar eventos como duplicados/simultáneos (en segundos):", 
                    min_value=0.0, 
                    max_value=60.0, 
                    value=1.0, 
                    step=0.5,
                    key="umbral_segundos",
                    help="Si un usuario registra varios eventos seguidos en un tiempo menor a este umbral, se considerarán ruido o doble clic, manteniendo solo el primero."
                )
                # ---------------------------------------------------

                if st.button("Aplicar Configuración y Limpiar Datos", icon=":material/play_circle:"):

                    df_raw = df_externo.copy()
                    df_raw["Case ID"] = df_raw[col_user].astype(str)
                    df_raw["Activity"] = df_raw[col_act].astype(str)
                    df_raw["timestamp"] = df_raw[col_time]

                    df_raw["workspace_raw"] = "Genérico"
                    df_raw["project_name"] = "Dataset Externo"
                    df_raw["original_actor_id"] = df_raw["Case ID"]

                    if col_extra != "Ninguna":
                        df_raw["education"] = df_raw[col_extra].astype(str)
                        st.session_state["col_agrupacion_generica"] = col_extra
                    else:
                        df_raw["education"] = "Sin Categoría"
                        st.session_state["col_agrupacion_generica"] = None

                    st.session_state["modo_generico"] = True

        # --- PIPELINE COMÚN DE LIMPIEZA ---
        if not df_raw.empty:
            with st.spinner("Aplicando limpieza y segmentación global..."):
                
                try:
                    df_raw["timestamp"] = pd.to_datetime(df_raw["timestamp"], unit="ms")
                except (ValueError, TypeError):
                    df_raw["timestamp"] = pd.to_datetime(df_raw["timestamp"], errors="coerce")

                df_raw = df_raw.dropna(subset=["timestamp"])
                df_raw = df_raw.sort_values(["Case ID", "timestamp"]).reset_index(drop=True)

                total_crudo = len(df_raw)

                df_raw["time_diff_sec"] = df_raw.groupby("Case ID")["timestamp"].diff().dt.total_seconds()
                actividad_anterior = df_raw.groupby("Case ID")["Activity"].shift(1)
                
                # --- PUNTO 7: APLICACIÓN DEL UMBRAL DINÁMICO ---
                # Sustituimos el '1' estático por la variable 'umbral_segundos' que definió el usuario
                es_ruido = ((df_raw["Activity"] == actividad_anterior) & (df_raw["time_diff_sec"] <= st.session_state["umbral_segundos"]))

                df_clean = df_raw[~es_ruido].copy()
                df_clean.drop(columns="time_diff_sec", inplace=True)
                ruido_eliminado = total_crudo - len(df_clean)

                df_clean["time_diff_sec"] = df_clean.groupby("Case ID")["timestamp"].diff().dt.total_seconds()
                nueva_sesion = ((df_clean["time_diff_sec"] > 1800) | df_clean["time_diff_sec"].isna())
                df_clean["session_num"] = nueva_sesion.groupby(df_clean["Case ID"]).cumsum()
                df_clean["Case ID"] = df_clean["Case ID"] + "_S" + df_clean["session_num"].astype(str)

                total_limpio = len(df_clean)
                total_sesiones = df_clean["Case ID"].nunique()
                total_usuarios = df_clean["original_actor_id"].nunique()

                # --- PUNTO 3: ICONO ACTUALIZADO ---
                st.success("Pipeline de preprocesamiento ejecutado correctamente.", icon=":material/check_circle:")

                c1, c2, c3, c4, c5 = st.columns(5)
                c1.metric("Trazas en crudo", total_crudo)

                # --- PUNTO 7: MÉTRICA DINÁMICA EN LA INTERFAZ ---
                # Ahora la tarjeta mostrará "(1.5s)", "(0.5s)", etc. según lo elegido
                c2.metric(f"Ruido filtrado ({st.session_state['umbral_segundos']}s)", f"-{ruido_eliminado}" if ruido_eliminado > 0 else "0")
                c3.metric("Trazas útiles", total_limpio)
                c4.metric("Usuarios únicos", total_usuarios)
                c5.metric("Sesiones (Casos)", total_sesiones)

                if "workspace_raw" in df_clean.columns:
                    df_clean["Workspace"] = df_clean["workspace_raw"].astype(str).str.strip()

                if "education" in df_clean.columns:
                    df_clean["education"] = df_clean["education"].astype(str).str.strip()

                # Guardamos el dataset final limpio en memoria
                st.session_state["df_clean"] = df_clean

                if not st.session_state.get("modo_generico", False):
                    st.divider()
                    st.subheader("Segmentación de Trazas (RF-PRE-04)")

                    df_designer = df_clean[df_clean["Workspace"].str.contains("Designer", case=False, na=False)].copy()
                    df_blocks = df_clean[df_clean["Workspace"].str.contains("Block", case=False, na=False)].copy()

                    c1, c2 = st.columns(2)
                    c1.metric("📐 Espacio: Designer", f"{len(df_designer)} eventos", f"{df_designer['Case ID'].nunique()} sesiones")
                    c2.metric("🧩 Espacio: Blocks", f"{len(df_blocks)} eventos", f"{df_blocks['Case ID'].nunique()} sesiones")

                    st.divider()
                    st.subheader("Distribución por Proyectos")
                    proyectos_counts = df_clean.groupby("project_name").agg(
                        Eventos=("Activity", "count"),
                        Sesiones=("Case ID", "nunique")
                    ).reset_index()
                    
                    cols_proj = st.columns(len(proyectos_counts))
                    for i, row in proyectos_counts.iterrows():
                        cols_proj[i].metric(f" {row['project_name']}", f"{row['Eventos']} eventos", f"{row['Sesiones']} sesiones")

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

                    st.session_state["df_designer"] = df_designer
                    st.session_state["df_blocks"] = df_blocks
                    st.session_state["df_high_school"] = df_high_school
                    st.session_state["df_university"] = df_university
                    st.session_state["df_other_education"] = df_other_education

                else:
                    st.divider()
                    st.subheader(" Vista Previa del Log Estandarizado")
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
    st.header(
        "Módulo 2: Descubrimiento de Procesos (DFG)", 
        icon=":material/account_tree:", 
        help="**Requisitos del módulo:** `Case ID` (Identificador), `Activity` (Verbo/Acción) y `timestamp` (Marca de tiempo)."
    )

    # --- BLINDAJE SI EL MÓDULO ESTÁ APAGADO ---
    if not activar_mod2:
        st.warning("El Módulo 2 está desactivado. Puedes encenderlo en la barra lateral.", icon=":material/pause_circle:")
    elif "df_clean" not in st.session_state:
        st.error("Debes completar la ingesta de datos en el Módulo 1 primero.", icon=":material/warning:")
    else:
        # --- FILTROS DE MINERÍA (Punto 6 completado) ---
        st.markdown("#### :material/tune: Ajustes del Grafo")
        
        tipo_grafo = st.radio(
            "Métrica del Grafo", 
            ["Frecuencias (Volumen)", "Rendimiento (Tiempos medios)", "Rendimiento (Tiempo total acumulado)"],
            horizontal=True
        )
        
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            slider_acts_val = st.slider(
                "Frecuencia mínima de Actividades", 
                0, 100, 20, 5, 
                format="%d%%",
                help="Filtra los nodos (eventos) poco frecuentes."
            )
        with col_f2:
            slider_paths_val = st.slider(
                "Frecuencia mínima de Transiciones", 
                0, 100, 20, 5, 
                format="%d%%",
                help="Filtra las flechas (rutas) poco frecuentes."
            )
        
        st.divider()
        
        slider_acts = slider_acts_val / 100.0
        slider_paths = slider_paths_val / 100.0
        
        # --- (A partir de aquí ya sigue tu código de pm4py) ---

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

        df_base = st.session_state["df_clean"]

        # --- PUNTO 2: LÓGICA MIT APP INVENTOR VS GENÉRICO ---
        if modo_analisis == "Caso de Estudio: MIT App Inventor":
            st.sidebar.markdown("---")
            st.sidebar.subheader("Modo de Análisis")
            modo_comparativa = st.sidebar.selectbox(
                "Agrupar y comparar por:",
                ["Cohorte (High School vs University)", "Proyecto de App Inventor"]
            )

            if modo_comparativa == "Cohorte (High School vs University)":
                c1, c2 = st.columns(2)
                with c1:
                    st.subheader("High School")
                    with st.spinner("Generando DFG..."):
                        df_hs = df_base[df_base['education'] == 'High school degree']
                        grafo_hs = generar_grafo_dfg(df_hs)
                        if grafo_hs: st.image(grafo_hs.pipe(format='png'), use_container_width=True)
                        else: st.warning("No hay datos suficientes.")

                with c2:
                    st.subheader(" University")
                    with st.spinner("Generando DFG..."):
                        df_uni = df_base[df_base['education'] == 'University degree']
                        grafo_uni = generar_grafo_dfg(df_uni)
                        if grafo_uni: st.image(grafo_uni.pipe(format='png'), use_container_width=True)
                        else: st.warning("No hay datos suficientes.")

            elif modo_comparativa == "Proyecto de App Inventor":
                proyectos = sorted(df_base["project_name"].unique())
                proyectos_sel = st.multiselect("Proyectos a visualizar:", proyectos, default=proyectos)
                
                if proyectos_sel:
                    columnas = st.columns(len(proyectos_sel))
                    for i, nombre_proyecto in enumerate(proyectos_sel):
                        with columnas[i]:
                            st.subheader(f" {nombre_proyecto}")
                            with st.spinner(f"Generando {nombre_proyecto}..."):
                                df_proj = df_base[df_base['project_name'] == nombre_proyecto]
                                grafo_proj = generar_grafo_dfg(df_proj)
                                if grafo_proj: st.image(grafo_proj.pipe(format='png'), use_container_width=True)
                                else: st.warning("No hay datos suficientes.")
        else:
            # --- COMPORTAMIENTO MODO GENÉRICO ---
            col_agrupacion = st.session_state.get("col_agrupacion_generica")
            
            if col_agrupacion:
                categorias = sorted(df_base["education"].unique()) # En el Wizard guardamos la extra aquí
                st.subheader(f":material/analytics Análisis comparativo por: {col_agrupacion}")
                cats_sel = st.multiselect("Selecciona las categorías a comparar:", categorias, default=categorias[:2] if len(categorias) > 1 else categorias)
                
                if cats_sel:
                    columnas = st.columns(len(cats_sel))
                    for i, cat in enumerate(cats_sel):
                        with columnas[i]:
                            st.markdown(f"**{cat}**")
                            with st.spinner("Generando..."):
                                df_cat = df_base[df_base['education'] == cat]
                                grafo = generar_grafo_dfg(df_cat)
                                if grafo: st.image(grafo.pipe(format='png'), use_container_width=True)
                                else: st.warning("No hay datos suficientes.")
            else:
                # ANTES:
# st.subheader("🌐 Grafo de Flujo Global")

# AHORA:
                st.subheader("Grafo de Flujo Global", icon=":material/public:", help="Visualización topológica de todas las trazas descubiertas. Utiliza los filtros para simplificar los caminos.")
                with st.spinner("Generando DFG global..."):
                    grafo_global = generar_grafo_dfg(df_base)
                    if grafo_global: 
                        st.image(grafo_global.pipe(format='png'), use_container_width=True)
                    else: 
                        st.warning("No hay datos suficientes para generar el grafo.")


# ============================================================
# TAB 3 - RENDIMIENTO Y ESTADÍSTICA
# ============================================================
with tab3:
    st.header(
    "Módulo 3: Rendimiento y Cuellos de Botella", 
    icon=":material/timer:", 
    help="**Requisitos del módulo:**\n"
            "- **Cuellos de Botella (PM4Py):** Requiere las columnas base (`Case ID`, `Activity`, `timestamp`).\n"
            "- **Contraste de Hipótesis (SciPy):** Requiere haber mapeado una **Columna de agrupación opcional** en el Wizard del Módulo 1 con al menos 2 categorías distintas."
)

    # --- PUNTOS 4 Y 6: BLINDAJE SI EL MÓDULO ESTÁ APAGADO O SIN DATOS ---
    if not activar_mod3:
        st.warning("El Módulo 3 está desactivado. Puedes encenderlo en la barra lateral.", icon=":material/pause_circle:")
    elif "df_clean" not in st.session_state:
        st.error("Debes completar la ingesta de datos en el Módulo 1 primero.", icon=":material/warning:")
    else:
        # 1. Recuperamos datos y calculamos Sojourn Times base
        df_stats = st.session_state["df_clean"].copy()
        df_stats['Sojourn_Time_sec'] = df_stats.groupby('Case ID')['timestamp'].diff(-1).dt.total_seconds().abs()
        df_stats = df_stats.dropna(subset=['Sojourn_Time_sec'])
        df_stats = df_stats[df_stats['Sojourn_Time_sec'] < 900] # Filtro de pausas > 15 min

        # --- SUBMÓDULO 3.1: LEADERBOARD DE CUELLOS DE BOTELLA (PM4PY CORE) ---
        st.subheader("1. Leaderboard: Top 5 Cuellos de Botella (Transiciones Lentas)")
        st.write("Identificación exacta de las transiciones con mayor demora calculadas desde el modelo de rendimiento de PM4Py.")
        
        min_freq = st.slider(
            "Frecuencia mínima de la transición", 
            min_value=1, max_value=50, value=5,
            help="Descarta transiciones atípicas. Si un paso solo ocurrió 1 vez y tardó mucho, es una anomalía aislada, no un cuello de botella estructural."
        )
        
        with st.spinner("Calculando matrices de rendimiento algorítmico..."):
            df_log = pm4py.format_dataframe(
                st.session_state["df_clean"].copy(), 
                case_id="Case ID", 
                activity_key="Activity", 
                timestamp_key="timestamp"
            )
            
            dfg_freq, _, _ = pm4py.discover_dfg(df_log)
            dfg_perf, _, _ = pm4py.discover_performance_dfg(df_log)
            
            datos_cuellos = []
            
            for arco, metricas in dfg_perf.items():
                frecuencia = dfg_freq.get(arco, 0)
                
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
                df_cuellos = df_cuellos.sort_values(by="Tiempo_Medio_sec", ascending=False).head(5).reset_index(drop=True)
                df_cuellos.index = df_cuellos.index + 1
                
                def formatear_tiempo(segundos):
                    m, s = divmod(int(segundos), 60)
                    h, m = divmod(m, 60)
                    if h > 0: return f"{h:02d}h {m:02d}m {s:02d}s"
                    elif m > 0: return f"{m:02d}m {s:02d}s"
                    else: return f"{s:02d}s"
                
                df_cuellos["Tiempo Medio"] = df_cuellos["Tiempo_Medio_sec"].apply(formatear_tiempo)
                df_cuellos["Tiempo Mediano"] = df_cuellos["Tiempo_Mediano_sec"].apply(formatear_tiempo)
                
                leaderboard_display = df_cuellos[["Transición", "Tiempo Medio", "Tiempo Mediano", "Frecuencia"]]
                
                c1, c2 = st.columns([1.2, 1])
                with c1:
                    st.dataframe(leaderboard_display, use_container_width=True)
                with c2:
                    fig, ax = plt.subplots(figsize=(6, 3))
                    top_5_chart = df_cuellos.iloc[::-1] 
                    sns.barplot(data=top_5_chart, x="Tiempo_Medio_sec", y="Transición", palette="Reds", ax=ax)
                    ax.set_xlabel("Tiempo Medio (Segundos)")
                    ax.set_ylabel("")
                    st.pyplot(fig)
            else:
                st.success("No se han encontrado cuellos de botella con la frecuencia mínima seleccionada.")

        st.divider()

        # --- SUBMÓDULO 3.2: ANÁLISIS ESTADÍSTICO (PUNTO 2 Y PUNTO 6) ---
        st.subheader("2. Análisis Estadístico y Contraste de Hipótesis")
        
        ejecutar_test = False
        
        # BIFURCACIÓN A: CASO DE ESTUDIO MIT APP INVENTOR
        if modo_analisis == "Caso de Estudio: MIT App Inventor":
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
                
            ejecutar_test = True

        # BIFURCACIÓN B: MOTOR UNIVERSAL (ARCHIVO EXTERNO)
        else:
            col_agrupacion = st.session_state.get("col_agrupacion_generica")
            
            # PUNTO 6: Error si no seleccionó columna opcional en el Wizard
            if not col_agrupacion:
                st.error(
                    " **Estructura insuficiente para el contraste estadístico:** No has seleccionado ninguna columna de agrupación opcional en el Wizard del Módulo 1. "
                    "Si deseas aplicar pruebas de hipótesis (T-Student / Mann-Whitney), regresa a la Pestaña 1 y mapea una variable categórica."
                )
            else:
                categorias_disp = sorted(df_stats["education"].dropna().unique().tolist())
                
                # PUNTO 6: Error si la columna solo tiene 1 categoría
                if len(categorias_disp) < 2:
                    st.error(
                        f"**Error de estructura en `{col_agrupacion}`:** Se han detectado menos de 2 categorías únicas ({categorias_disp}). "
                        "El contraste de hipótesis requiere al menos dos grupos independientes para comparar."
                    )
                else:
                    st.markdown(f"Comparando tiempos de permanencia (*Sojourn Times*) según la columna **`{col_agrupacion}`**:")
                    col_sel1, col_sel2 = st.columns(2)
                    with col_sel1:
                        label_A = st.selectbox("Selecciona el Grupo A:", categorias_disp, index=0)
                    with col_sel2:
                        label_B = st.selectbox("Selecciona el Grupo B:", categorias_disp, index=1 if len(categorias_disp) > 1 else 0)
                    
                    if label_A == label_B:
                        st.warning(" Debes seleccionar dos categorías diferentes para ejecutar el contraste.")
                    else:
                        grupo_A = df_stats[df_stats['education'] == label_A]['Sojourn_Time_sec']
                        grupo_B = df_stats[df_stats['education'] == label_B]['Sojourn_Time_sec']
                        ejecutar_test = True

        # --- MOTOR DE CÁLCULO SCIPY (COMÚN SI PASA LAS VALIDACIONES) ---
        if ejecutar_test:
            col_st1, col_st2 = st.columns(2)
            col_st1.metric(f"Mediana tiempo ({label_A})", f"{grupo_A.median():.2f} s" if not grupo_A.empty else "N/A", f"{len(grupo_A)} eventos válidos")
            col_st2.metric(f"Mediana tiempo ({label_B})", f"{grupo_B.median():.2f} s" if not grupo_B.empty else "N/A", f"{len(grupo_B)} eventos válidos")
            
            if len(grupo_A) > 10 and len(grupo_B) > 10:
                with st.spinner("Calculando test estadísticos..."):
                    stat_shapiro_A, p_shapiro_A = stats.shapiro(grupo_A.sample(min(len(grupo_A), 5000), random_state=42))
                    stat_shapiro_B, p_shapiro_B = stats.shapiro(grupo_B.sample(min(len(grupo_B), 5000), random_state=42))
                    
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
                st.error(f":material/warning **Muestra insuficiente:** Se requieren más de 10 eventos válidos en cada grupo para garantizar validez estadística (Grupo A: {len(grupo_A)}, Grupo B: {len(grupo_B)}).")

# ============================================================
# TAB 4 - VISUALIZACIONES Y EXPORTACIÓN DE GRÁFICOS
# ============================================================
with tab4:
    if modo_analisis == "Caso de Estudio: MIT App Inventor":
        st.header(
    "Módulo 4: Visualizaciones Gráficas", 
    icon=":material/bar_chart:", 
    help="**Requisitos del módulo:**\n"
                "- **Top 10 Actividades:** Requiere únicamente las columnas base (`Case ID`, `Activity`, `timestamp`).\n"
                "- **Gráficos Comparativos (Esfuerzo, Distribución y Proporciones):** Requieren haber mapeado una **Columna de agrupación opcional** en el Wizard del Módulo 1 con al menos 2 categorías."
)
        
    else:
        st.header(
    "Módulo 4: Visualizaciones Gráficas", 
    icon=":material/bar_chart:", 
    help="**Requisitos del módulo:**\n"
                "- **Top 10 Actividades:** Requiere únicamente las columnas base (`Case ID`, `Activity`, `timestamp`).\n"
                "- **Gráficos Comparativos (Esfuerzo, Distribución y Proporciones):** Requieren haber mapeado una **Columna de agrupación opcional** en el Wizard del Módulo 1 con al menos 2 categorías."
)
    

    # --- PUNTOS 4 Y 6: BLINDAJE SI EL MÓDULO ESTÁ APAGADO O SIN DATOS ---
    if not activar_mod4:
        st.warning(":material/pause_circle: El Módulo 4 está desactivado. Puedes encenderlo desde la barra lateral.")
    elif "df_clean" not in st.session_state:
        st.error(":material/warning Debes completar la ingesta de datos en el Módulo 1 primero.")
    else:
        sns.set_theme(style="whitegrid", context="paper")
        
        df_vis = st.session_state['df_clean'].copy()
        df_vis['Sojourn_Time_sec'] = df_vis.groupby('Case ID')['timestamp'].diff(-1).dt.total_seconds().abs()
        df_vis_time = df_vis[df_vis['Sojourn_Time_sec'] < 900].copy()
        
        # ============================================================
        # BIFURCACIÓN A: CASO DE ESTUDIO MIT APP INVENTOR (INTACTO)
        # ============================================================
        if modo_analisis == "Caso de Estudio: MIT App Inventor":
            col_v1, col_v2 = st.columns(2)
            
            with col_v1:
                st.subheader("1. Esfuerzo Cognitivo (Boxplot)")
                st.write("Justificación visual del Test Mann-Whitney (Designer vs Blocks)")
                
                fig1, ax1 = plt.subplots(figsize=(6, 5))
                df_ws = df_vis_time[df_vis_time['Workspace'].str.contains('Designer|Block', case=False, na=False)].copy()
                df_ws['Workspace_Norm'] = df_ws['Workspace'].apply(lambda x: 'Designer' if 'designer' in str(x).lower() else 'Blocks')
                
                if not df_ws.empty:
                    sns.boxplot(data=df_ws, x='Workspace_Norm', y='Sojourn_Time_sec', ax=ax1, palette="Set2")
                    ax1.set_title("Distribución de Tiempos de Permanencia (Sojourn Times)")
                    ax1.set_ylabel("Segundos")
                    ax1.set_xlabel("Entorno de Trabajo")
                    ax1.set_ylim(0, 100) 
                    st.pyplot(fig1)
                else:
                    st.warning("No hay datos suficientes de Designer/Blocks.")
                
            with col_v2:
                st.subheader("2. Distribución de la Muestra")
                st.write("Volumen de eventos analizados por cohorte")
                
                fig2, ax2 = plt.subplots(figsize=(6, 5))
                df_cohort = df_vis[df_vis['education'].isin(['High school degree', 'University degree'])]
                
                if not df_cohort.empty:
                    sns.countplot(data=df_cohort, x='education', ax=ax2, palette="Pastel1")
                    ax2.set_title("Volumen de Interacciones por Nivel Educativo")
                    ax2.set_ylabel("Número de Eventos")
                    ax2.set_xlabel("Cohorte")
                    st.pyplot(fig2)
                else:
                    st.warning("No hay datos suficientes de cohortes.")
                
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
            df_pie = df_vis[df_vis['Workspace'].str.contains('Designer|Block', case=False, na=False)].copy()
            df_pie['Workspace_Norm'] = df_pie['Workspace'].apply(lambda x: 'Designer' if 'designer' in str(x).lower() else 'Blocks')
            workspace_counts = df_pie['Workspace_Norm'].value_counts()
            
            if not workspace_counts.empty and workspace_counts.sum() > 0:
                colores_pastel = sns.color_palette("Set2")[0:2]
                ax4.pie(
                    workspace_counts, labels=workspace_counts.index, autopct='%1.2f%%', 
                    startangle=90, colors=colores_pastel, 
                    wedgeprops={'edgecolor': 'white', 'linewidth': 1.5},
                    textprops={'fontsize': 10}
                ) 
                ax4.set_title("Proporción de Eventos", fontsize=12)
                st.pyplot(fig4, use_container_width=False)
            else:
                st.warning("No hay datos suficientes para el gráfico de proporciones.")

        # ============================================================
        # BIFURCACIÓN B: MOTOR UNIVERSAL (ARCHIVO xAPI EXTERNO)
        # ============================================================
        else:
            col_agrupacion = st.session_state.get("col_agrupacion_generica")
            categorias_validas = df_vis['education'].dropna().unique() if col_agrupacion else []
            tiene_agrupacion_valida = (col_agrupacion is not None) and (len(categorias_validas) >= 2)

            col_v1, col_v2 = st.columns(2)
            
            with col_v1:
                st.subheader("1. Tiempos de Permanencia por Categoría (Boxplot)")
                if not col_agrupacion:
                    st.error(":material/close: **Estructura insuficiente:** No se ha seleccionado una columna de agrupación en el Wizard del Módulo 1 para generar este gráfico.")
                elif not tiene_agrupacion_valida:
                    st.error(f":material/close: **Estructura inválida:** La columna `{col_agrupacion}` debe contener al menos 2 categorías distintas.")
                elif df_vis_time.empty:
                    st.error(":material/close: **Datos insuficientes:** No hay marcas de tiempo válidas para calcular tiempos de permanencia.")
                else:
                    st.write(f"Distribución de *Sojourn Times* según **`{col_agrupacion}`**")
                    top_cats = df_vis_time['education'].value_counts().nlargest(6).index
                    df_box_gen = df_vis_time[df_vis_time['education'].isin(top_cats)]
                    
                    fig1, ax1 = plt.subplots(figsize=(6, 5))
                    sns.boxplot(data=df_box_gen, x='education', y='Sojourn_Time_sec', ax=ax1, palette="Set2")
                    ax1.set_title(f"Tiempos de Permanencia por {col_agrupacion}")
                    ax1.set_ylabel("Segundos")
                    ax1.set_xlabel(col_agrupacion)
                    ax1.tick_params(axis='x', rotation=25)
                    q95 = df_box_gen['Sojourn_Time_sec'].quantile(0.95)
                    if pd.notna(q95) and q95 > 0:
                        ax1.set_ylim(0, q95 * 1.2)
                    st.pyplot(fig1)

            with col_v2:
                st.subheader("2. Distribución de la Muestra por Categoría")
                if not col_agrupacion:
                    st.error("❌ **Estructura insuficiente:** No se ha seleccionado una columna de agrupación en el Wizard del Módulo 1 para generar este gráfico.")
                elif not tiene_agrupacion_valida:
                    st.error(f"❌ **Estructura inválida:** La columna `{col_agrupacion}` debe contener al menos 2 categorías distintas.")
                else:
                    st.write(f"Volumen de eventos registrados según **`{col_agrupacion}`**")
                    top_cats_count = df_vis['education'].value_counts().nlargest(6).index
                    df_count_gen = df_vis[df_vis['education'].isin(top_cats_count)]
                    
                    fig2, ax2 = plt.subplots(figsize=(6, 5))
                    sns.countplot(data=df_count_gen, x='education', ax=ax2, palette="Pastel1", order=top_cats_count)
                    ax2.set_title(f"Volumen de Eventos por {col_agrupacion}")
                    ax2.set_ylabel("Número de Eventos")
                    ax2.set_xlabel(col_agrupacion)
                    ax2.tick_params(axis='x', rotation=25)
                    st.pyplot(fig2)

            st.divider()
            
            st.subheader("3. Top 10 Actividades Más Frecuentes")
            st.write("Visión general de las acciones más repetidas en el registro de eventos")
            
            top_acts = df_vis['Activity'].value_counts().nlargest(10).reset_index()
            top_acts.columns = ['Activity', 'Count']
            
            if not top_acts.empty:
                fig3, ax3 = plt.subplots(figsize=(10, 5))
                sns.barplot(data=top_acts, y='Activity', x='Count', ax=ax3, palette="viridis")
                ax3.set_title("Top 10 Actividades / Verbos (Global)")
                ax3.set_xlabel("Frecuencia Absoluta (Eventos)")
                ax3.set_ylabel("Actividad")
                st.pyplot(fig3)
            else:
                st.error("❌ **Error de estructura:** No se han encontrado actividades válidas para graficar.")

            st.divider()
            
            st.subheader("4. Proporción de Interacciones por Categoría")
            if not col_agrupacion:
                st.error("❌ **Estructura insuficiente:** No se ha seleccionado una columna de agrupación en el Wizard del Módulo 1 para generar el gráfico circular.")
            elif not tiene_agrupacion_valida:
                st.error(f"❌ **Estructura inválida:** La columna `{col_agrupacion}` necesita al menos 2 categorías para calcular proporciones.")
            else:
                st.write(f"Reparto porcentual de eventos según **`{col_agrupacion}`**")
                cat_counts = df_vis['education'].value_counts().nlargest(6)
                
                fig4, ax4 = plt.subplots(figsize=(4, 4))
                colores_pastel = sns.color_palette("Set2")[0:len(cat_counts)]
                ax4.pie(
                    cat_counts, labels=cat_counts.index, autopct='%1.2f%%', 
                    startangle=90, colors=colores_pastel, 
                    wedgeprops={'edgecolor': 'white', 'linewidth': 1.5},
                    textprops={'fontsize': 10}
                )
                ax4.set_title(f"Proporción por {col_agrupacion}", fontsize=12)
                st.pyplot(fig4, use_container_width=False)