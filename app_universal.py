import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import pm4py
from pm4py.visualization.dfg import visualizer as dfg_visualizer
import graphviz
from scipy import stats
import matplotlib.pyplot as plt
import seaborn as sns
import json
import os
from datetime import datetime
from sqlalchemy import create_engine

# Cacheamos el "motor" para no abrir 1000 conexiones a la base de datos
@st.cache_resource
def init_engine_universal(uri):
    return create_engine(uri)

# Cacheamos la descarga de datos. El guion bajo en _engine le dice a Streamlit que no intente cachear el objeto de conexión
@st.cache_data
def fetch_data_sql(_engine, query):
    return pd.read_sql(query, _engine)

# --- INICIALIZACIÓN DE VARIABLES DE ESTADO ---
if "umbral_segundos" not in st.session_state:
    st.session_state["umbral_segundos"] = 1.0

# CONFIGURACIÓN E INICIO
st.set_page_config(
    page_title="EPM Engine | xAPI",
    page_icon=":material/account_tree:",
    layout="wide",
    initial_sidebar_state="expanded"
)

# BARRA LATERAL
with st.sidebar:
    import os
    if os.path.exists("logo.jpg"):
        st.image("logo.jpg", use_container_width=True)
    st.title("EPM Engine", icon=":material/settings:")
    st.markdown("**Motor de Minería de Procesos (xAPI)**")
    st.markdown("Autor: Diego Gómez Ramírez")
    st.divider()
    
    st.subheader("Módulos Activos", icon=":material/extension:", help="Selecciona qué partes del pipeline analítico deseas ejecutar para optimizar el rendimiento.")
    st.caption("Activa solo los módulos que necesites analizar.")
    
    # Usamos st.toggle (interruptores modernos) en lugar de checkbox
    activar_mod2 = st.toggle("Módulo 2: Descubrimiento DFG", value=True)
    activar_mod3 = st.toggle("Módulo 3: Rendimiento y Estadística", value=True)
    activar_mod4 = st.toggle("Módulo 4: Visualizaciones", value=True)

# TÍTULO PRINCIPAL
st.title("Motor de Minería de Procesos (xAPI)")

# PESTAÑAS PRINCIPALES 
tab1, tab2, tab3, tab4 = st.tabs([
    ":material/download: 1. Ingesta y Limpieza", 
    ":material/account_tree: 2. Descubrimiento (DFG)", 
    ":material/timer: 3. Rendimiento",
    ":material/bar_chart: 4. Visualizaciones"
])

# MÓDULO 1: INGESTA, LIMPIEZA Y ESTRUCTURACIÓN 

with tab1:
    st.header(
        "Módulo 1: Ingesta, Limpieza y Estructuración", 
        icon=":material/download:", 
        help="Requisitos: El archivo debe contener Case ID, Activity y Timestamp. Filtra eventos en intervalos configurables."
    )
    
    st.info("El sistema mapeará tu archivo xAPI y aplicará algoritmos heurísticos para limpiar clics repetidos (ruido temporal) y segmentar automáticamente las sesiones de aprendizaje.")
        
    st.divider()
    df_raw = pd.DataFrame()

    try:
        # SELECTOR DE MÉTODO DE INGESTA 
        metodo_ingesta = st.radio(
            "Selecciona el origen de los datos:",
            ["Archivo Local (.csv, .json)", "Conexión a Base de Datos (SQL)"],
            horizontal=True
        )
        
        df_externo = pd.DataFrame()

        # OPCIÓN A: ARCHIVO LOCAL
        if metodo_ingesta == "Archivo Local (.csv, .json)":
            archivo_subido = st.file_uploader("Sube tu log de eventos (.csv o .json)", type=["csv", "json"])
            
            if archivo_subido is not None:
                with st.spinner("Leyendo archivo..."):
                    if archivo_subido.name.endswith('.csv'):
                        df_externo = pd.read_csv(archivo_subido)
                    else:
                        data = json.load(archivo_subido)
                        df_externo = pd.json_normalize(data)
                        
        # OPCIÓN B: BASE DE DATOS
        else:
            st.info("Introduce la cadena de conexión (URI) y la consulta SQL para extraer los datos.", icon=":material/database:")
            col_db1, col_db2 = st.columns([1, 2])
            
            with col_db1:
                # type="password" oculta las credenciales en la pantalla
                db_uri = st.text_input("URI de Conexión (ej. postgresql://user:pass@host/db):", type="password")
            with col_db2:
                db_query = st.text_area("Consulta SQL:", value="SELECT * FROM mi_tabla LIMIT 10000", height=68)
                
            if db_uri and db_query:
                try:
                    with st.spinner("Conectando a la base de datos y ejecutando consulta..."):
                        motor_bd = init_engine_universal(db_uri)
                        df_externo = fetch_data_sql(motor_bd, db_query)
                        st.success(f"Conexión exitosa. Se han descargado {len(df_externo)} registros.", icon=":material/check_circle:")
                except Exception as e:
                    st.error(f"Error de conexión o en la consulta SQL: {e}", icon=":material/error:")

        # WIZARD DE CONFIGURACIÓN
        if not df_externo.empty:
            columnas = df_externo.columns.tolist()

            st.info("**Wizard de Configuración:** Hemos detectado las columnas de tu archivo. Por favor, mapea los campos requeridos para la Minería de Procesos:", icon=":material/auto_fix_high:")
            
            col_w1, col_w2, col_w3 = st.columns(3)
            with col_w1:
                col_user = st.selectbox(":material/person: Identificador de Usuario (Case ID)", columnas, index=0)
            with col_w2:
                col_act = st.selectbox(":material/target: Actividad o Verbo", columnas, index=1 if len(columnas) > 1 else 0)
            with col_w3:
                col_time = st.selectbox(":material/schedule: Marca de Tiempo (Timestamp)", columnas, index=2 if len(columnas) > 2 else 0)

            col_extra = st.selectbox(":material/analytics: (Opcional) Columna de agrupación para análisis comparativo:", ["Ninguna"] + columnas)

            #FILTRO DE LIMPIEZA TEMPORAL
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

            if st.button("Aplicar Configuración y Limpiar Datos", icon=":material/play_circle:"):

                df_raw = df_externo.copy()
                df_raw["Case ID"] = df_raw[col_user].astype(str)
                df_raw["Activity"] = df_raw[col_act].astype(str)
                df_raw["timestamp"] = df_raw[col_time]

                # Campos comodín para asegurar compatibilidad en scripts posteriores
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

            #  PIPELINE COMÚN DE LIMPIEZA
            if not df_raw.empty:
                with st.spinner("Aplicando limpieza y segmentación global..."):
                    
                    try:
                        df_raw["timestamp"] = pd.to_datetime(df_raw["timestamp"], unit="ms")
                    except (ValueError, TypeError):
                        df_raw["timestamp"] = pd.to_datetime(df_raw["timestamp"], errors="coerce")

                    df_raw = df_raw.dropna(subset=["timestamp"])
                    df_raw = df_raw.sort_values(["Case ID", "timestamp"]).reset_index(drop=True)

                    total_crudo = len(df_raw)

                    # Filtrado de ruido temporal dinámico
                    df_raw["time_diff_sec"] = df_raw.groupby("Case ID")["timestamp"].diff().dt.total_seconds()
                    actividad_anterior = df_raw.groupby("Case ID")["Activity"].shift(1)
                    
                    es_ruido = ((df_raw["Activity"] == actividad_anterior) & (df_raw["time_diff_sec"] <= st.session_state["umbral_segundos"]))

                    df_clean = df_raw[~es_ruido].copy()
                    df_clean.drop(columns="time_diff_sec", inplace=True)
                    ruido_eliminado = total_crudo - len(df_clean)

                    # Segmentación de sesiones (Inactividad > 30 min)
                    df_clean["time_diff_sec"] = df_clean.groupby("Case ID")["timestamp"].diff().dt.total_seconds()
                    nueva_sesion = ((df_clean["time_diff_sec"] > 1800) | df_clean["time_diff_sec"].isna())
                    df_clean["session_num"] = nueva_sesion.groupby(df_clean["Case ID"]).cumsum()
                    df_clean["Case ID"] = df_clean["Case ID"] + "_S" + df_clean["session_num"].astype(str)

                    total_limpio = len(df_clean)
                    total_sesiones = df_clean["Case ID"].nunique()
                    total_usuarios = df_clean["original_actor_id"].nunique()

                    st.success("Pipeline de preprocesamiento ejecutado correctamente.", icon=":material/check_circle:")

                    # Métricas clave
                    c1, c2, c3, c4, c5 = st.columns(5)
                    c1.metric("Trazas en crudo", total_crudo)
                    c2.metric(f"Ruido filtrado ({st.session_state['umbral_segundos']}s)", f"-{ruido_eliminado}" if ruido_eliminado > 0 else "0")
                    c3.metric("Trazas útiles", total_limpio)
                    c4.metric("Usuarios únicos", total_usuarios)
                    c5.metric("Sesiones (Casos)", total_sesiones)

                    if "workspace_raw" in df_clean.columns:
                        df_clean["Workspace"] = df_clean["workspace_raw"].astype(str).str.strip()

                    if "education" in df_clean.columns:
                        df_clean["education"] = df_clean["education"].astype(str).str.strip()

                    # Guardado en memoria
                    st.session_state["df_clean"] = df_clean

        #VISTA PREVIA Y DESCARGA
        if "df_clean" in st.session_state and not st.session_state["df_clean"].empty:
            df_mostrar = st.session_state["df_clean"]

            st.divider()
            st.subheader("Vista Previa del Log Estandarizado")
            st.write("Se muestran los 10 primeros registros. Puedes descargar el log completo con el botón inferior:")
            st.dataframe(
                df_mostrar[["Case ID", "Activity", "timestamp", "education"]].head(10),
                use_container_width=True
            )

            st.download_button(
                label="Descargar log completo (.csv)",
                data=df_mostrar.to_csv(index=False).encode("utf-8"),
                file_name="log_estandarizado_completo.csv",
                mime="text/csv",
                icon=":material/download:"
            )

    except Exception as e:
        st.error(f"Error crítico en el pipeline de datos: {e}")
with tab2:
    st.header(
        "Módulo 2: Descubrimiento de Procesos (DFG)", 
        icon=":material/account_tree:", 
        help="**Requisitos del módulo:** `Case ID` (Identificador), `Activity` (Verbo/Acción) y `timestamp` (Marca de tiempo)."
    )

    # BLINDAJE SI EL MÓDULO ESTÁ APAGADO
    if not activar_mod2:
        st.warning("El Módulo 2 está desactivado. Puedes encenderlo en la barra lateral.", icon=":material/pause_circle:")
    elif "df_clean" not in st.session_state:
        st.error("Debes completar la ingesta de datos en el Módulo 1 primero.", icon=":material/warning:")
    else:
        #  FILTROS DE MINERÍA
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

            # Cálculo de umbrales basado en los sliders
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

        # RENDERIZADO DEL GRAFO
        col_agrupacion = st.session_state.get("col_agrupacion_generica")

        if col_agrupacion:
            
            categorias = sorted(df_base["education"].unique())

            st.subheader(f"Análisis comparativo por: {col_agrupacion}", icon=":material/analytics:")
            cats_sel = st.multiselect(
                "Selecciona las categorías a comparar:",
                categorias,
                default=categorias[:2] if len(categorias) > 1 else categorias,
            )

            if cats_sel:
                columnas = st.columns(len(cats_sel))
                for i, cat in enumerate(cats_sel):
                    with columnas[i]:
                        st.markdown(f"**{cat}**")
                        with st.spinner(f"Generando grafo para {cat}..."):
                            df_cat = df_base[df_base['education'] == cat]
                            grafo = generar_grafo_dfg(df_cat)
                            if grafo:
                                st.image(grafo.pipe(format='png'), use_container_width=True)
                            else:
                                st.warning("No hay datos suficientes.", icon=":material/warning:")

        else:
            # Si el usuario no eligió columna de agrupación, mostramos el global
            st.subheader(
                "Grafo de Flujo Global",
                icon=":material/public:",
                help="Visualización topológica de todas las trazas descubiertas. Utiliza los filtros para simplificar los caminos.",
            )
            with st.spinner("Generando DFG global..."):
                grafo_global = generar_grafo_dfg(df_base)
                if grafo_global:
                    st.image(grafo_global.pipe(format='png'), use_container_width=True)
                else:
                    st.warning("No hay datos suficientes para generar el grafo.", icon=":material/warning:")

# MÓDULO 3: RENDIMIENTO Y ESTADÍSTICA 

with tab3:
    st.header(
        "Módulo 3: Rendimiento y Cuellos de Botella", 
        icon=":material/timer:", 
        help="**Requisitos del módulo:**\n"
             "- **Cuellos de Botella (PM4Py):** Requiere las columnas base (`Case ID`, `Activity`, `timestamp`).\n"
             "- **Contraste de Hipótesis (SciPy):** Requiere haber mapeado una **Columna de agrupación opcional** en el Wizard del Módulo 1 con al menos 2 categorías distintas."
    )

    #  BLINDAJE SI EL MÓDULO ESTÁ APAGADO O SIN DATOS 
    if not activar_mod3:
        st.warning("El Módulo 3 está desactivado. Puedes encenderlo en la barra lateral.", icon=":material/pause_circle:")
    elif "df_clean" not in st.session_state:
        st.error("Debes completar la ingesta de datos en el Módulo 1 primero.", icon=":material/warning:")
    else:
        # 1. Recuperamos datos y calculamos Sojourn Times base
        df_stats = st.session_state["df_clean"].copy()
        
        # El Sojourn time (tiempo de estancia) es universal para cualquier proceso
        df_stats['Sojourn_Time_sec'] = df_stats.groupby('Case ID')['timestamp'].diff(-1).dt.total_seconds().abs()
        df_stats = df_stats.dropna(subset=['Sojourn_Time_sec'])
        df_stats = df_stats[df_stats['Sojourn_Time_sec'] < 900] # Filtro de pausas > 15 min (900s)

        #  SUBMÓDULO 3.1: LEADERBOARD DE TRANSICIONES LENTAS
        st.subheader("1. Leaderboard: Top 5 Transiciones con Mayor Duración")
        st.write("Identificación de las transiciones con mayor tiempo mediano entre eventos consecutivos (filtrando pausas > 15 min).")
        
        min_freq = st.slider(
            "Frecuencia mínima de la transición", 
            min_value=1, max_value=50, value=15,
            help="Descarta transiciones atípicas con pocas ocurrencias."
        )

        with st.spinner("Calculando tiempos entre transiciones..."):
            df_trans = st.session_state["df_clean"].sort_values(["Case ID", "timestamp"]).copy()
            df_trans["next_act"] = df_trans.groupby("Case ID")["Activity"].shift(-1)
            df_trans["dur_sec"] = df_trans.groupby("Case ID")["timestamp"].diff(-1).dt.total_seconds().abs()
            df_trans = df_trans.dropna(subset=["next_act", "dur_sec"])
            df_trans = df_trans[df_trans["dur_sec"] <= 900]  # Filtro fijo de pausas > 15 min

            df_trans["Transición"] = df_trans["Activity"] + " ➔ " + df_trans["next_act"]

            resumen = df_trans.groupby("Transición")["dur_sec"].agg(
                Frecuencia="count",
                Tiempo_Mediano_sec="median",
                Q1=lambda x: x.quantile(0.25),
                Q3=lambda x: x.quantile(0.75),
                Tiempo_Medio_sec="mean"
            ).reset_index()

            resumen["RIC_sec"] = resumen["Q3"] - resumen["Q1"]
            df_cuellos = resumen[resumen["Frecuencia"] >= min_freq].sort_values(
                by="Tiempo_Mediano_sec", ascending=False
            ).head(5).reset_index(drop=True)

            if not df_cuellos.empty:
                df_cuellos.index = df_cuellos.index + 1

                def formatear_tiempo(segundos):
                    m, s = divmod(int(segundos), 60)
                    h, m = divmod(m, 60)
                    if h > 0: return f"{h:02d}h {m:02d}m {s:02d}s"
                    elif m > 0: return f"{m:02d}m {s:02d}s"
                    else: return f"{s:02d}s"

                df_cuellos["Mediana"] = df_cuellos["Tiempo_Mediano_sec"].apply(formatear_tiempo)
                df_cuellos["RIC"] = df_cuellos["RIC_sec"].apply(formatear_tiempo)
                df_cuellos["Media"] = df_cuellos["Tiempo_Medio_sec"].apply(formatear_tiempo)

                leaderboard_display = df_cuellos[["Transición", "Frecuencia", "Mediana", "RIC", "Media"]]

                c1, c2 = st.columns([1.2, 1])
                with c1:
                    st.dataframe(leaderboard_display, use_container_width=True)
                with c2:
                    fig, ax = plt.subplots(figsize=(6, 3))
                    top_5_chart = df_cuellos.iloc[::-1]
                    sns.barplot(data=top_5_chart, x="Tiempo_Mediano_sec", y="Transición", hue="Transición", palette="Reds", legend=False, ax=ax)
                    ax.set_xlabel("Tiempo Mediano (Segundos)")
                    ax.set_ylabel("")
                    plt.tight_layout()
                    st.pyplot(fig)
            else:
                st.info("No se han encontrado transiciones con la frecuencia mínima seleccionada.", icon=":material/info:")

        st.divider()

#SUBMÓDULO 3.2: ANÁLISIS ESTADÍSTICO
        st.subheader("2. Análisis Estadístico y Contraste de Hipótesis")

        ejecutar_test = False
        col_agrupacion = st.session_state.get("col_agrupacion_generica")

        # Unidad de agregación para garantizar independencia (estudiante si existe, si no sesión)
        col_sujeto = "original_actor_id" if "original_actor_id" in df_stats.columns else "Case ID"
        etiqueta_sujeto = "estudiantes" if col_sujeto == "original_actor_id" else "sesiones"

        if not col_agrupacion:
            st.error(
                "**Estructura insuficiente para el contraste estadístico:** No has seleccionado ninguna columna de agrupación opcional en el Wizard del Módulo 1. "
                "Si deseas aplicar pruebas de hipótesis, regresa a la Pestaña 1 y mapea una variable categórica."
            )
        else:
            categorias_disp = sorted(df_stats["education"].dropna().unique().tolist())

            if len(categorias_disp) < 2:
                st.error(
                    f"**Error de estructura en `{col_agrupacion}`:** Se han detectado menos de 2 categorías únicas ({categorias_disp}). "
                    "El contraste de hipótesis requiere al menos dos grupos para comparar."
                )
            else:
                st.markdown(
                    f"Comparando medianas por **{etiqueta_sujeto}** del tiempo hasta el siguiente evento ($\le 15$ min) según **`{col_agrupacion}`**:"
                )

                col_sel1, col_sel2 = st.columns(2)
                with col_sel1:
                    label_A = st.selectbox("Selecciona el Grupo A:", categorias_disp, index=0)
                with col_sel2:
                    label_B = st.selectbox("Selecciona el Grupo B:", categorias_disp, index=1 if len(categorias_disp) > 1 else 0)

                if label_A == label_B:
                    st.warning("Debes seleccionar dos categorías diferentes para ejecutar el contraste.", icon=":material/warning:")
                else:
                    # Agregación por sujeto (1 mediana por estudiante/sesión y grupo)
                    med_A = df_stats[df_stats["education"] == label_A].groupby(col_sujeto)["Sojourn_Time_sec"].median()
                    med_B = df_stats[df_stats["education"] == label_B].groupby(col_sujeto)["Sojourn_Time_sec"].median()

                    sujetos_comunes = med_A.index.intersection(med_B.index)
                    es_pareado = len(sujetos_comunes) >= 10

                    if es_pareado:
                        grupo_A = med_A.loc[sujetos_comunes]
                        grupo_B = med_B.loc[sujetos_comunes]
                    else:
                        grupo_A = med_A
                        grupo_B = med_B

                    ejecutar_test = True

        # MOTOR DE CÁLCULO SCIPY 
        if ejecutar_test:
            iqr_A = grupo_A.quantile(0.75) - grupo_A.quantile(0.25) if not grupo_A.empty else 0
            iqr_B = grupo_B.quantile(0.75) - grupo_B.quantile(0.25) if not grupo_B.empty else 0

            col_st1, col_st2 = st.columns(2)
            col_st1.metric(
                f"Mediana ({label_A})",
                f"{grupo_A.median():.2f} s" if not grupo_A.empty else "N/A",
                f"RIC: {iqr_A:.2f} s | {len(grupo_A)} {etiqueta_sujeto}"
            )
            col_st2.metric(
                f"Mediana ({label_B})",
                f"{grupo_B.median():.2f} s" if not grupo_B.empty else "N/A",
                f"RIC: {iqr_B:.2f} s | {len(grupo_B)} {etiqueta_sujeto}"
            )

            if len(grupo_A) > 10 and len(grupo_B) > 10:
                with st.spinner("Calculando test estadísticos..."):
                    if es_pareado:
                        diferencias = grupo_B - grupo_A
                        _, p_shapiro = stats.shapiro(diferencias.sample(min(len(diferencias), 5000), random_state=42))
                        is_normal = p_shapiro > 0.05

                        if is_normal:
                            test_name = "T-Student Pareada (Paramétrico)"
                            stat_test, p_test = stats.ttest_rel(grupo_A, grupo_B)
                        else:
                            test_name = "Wilcoxon de rangos con signo (No Paramétrico, Pareado)"
                            stat_test, p_test = stats.wilcoxon(grupo_A, grupo_B, alternative="two-sided")
                    else:
                        _, p_shapiro_A = stats.shapiro(grupo_A.sample(min(len(grupo_A), 5000), random_state=42))
                        _, p_shapiro_B = stats.shapiro(grupo_B.sample(min(len(grupo_B), 5000), random_state=42))
                        is_normal = (p_shapiro_A > 0.05) and (p_shapiro_B > 0.05)

                        if is_normal:
                            test_name = "T-Student de Welch (Paramétrico, Independiente)"
                            stat_test, p_test = stats.ttest_ind(grupo_A, grupo_B, equal_var=False)
                        else:
                            test_name = "Mann-Whitney U (No Paramétrico, Independiente)"
                            stat_test, p_test = stats.mannwhitneyu(grupo_A, grupo_B, alternative="two-sided")

                    p_str = f"{p_test:.3e}" if p_test < 0.0001 else f"{p_test:.5f}"

                    st.markdown(f"**Diseño detectado:** {'Muestras pareadas' if es_pareado else 'Muestras independientes'} (agregado por `{col_sujeto}`).")
                    st.markdown(f"**Verificación de Supuestos (Shapiro-Wilk):** Los datos **{'SÍ' if is_normal else 'NO'}** siguen una distribución normal.")
                    st.markdown(f"**Prueba Seleccionada:** {test_name}")
                    st.markdown(f"**Estadístico:** `{stat_test:.2f}` | **P-Valor resultante:** `{p_str}`")

                    if p_test < 0.05:
                        st.success(
                            f"**Conclusión (α=0.05):** Se RECHAZA la Hipótesis Nula. Existen diferencias **estadísticamente significativas** en los tiempos entre eventos entre '{label_A}' y '{label_B}'.",
                            icon=":material/science:"
                        )
                    else:
                        st.info(
                            f"**Conclusión (α=0.05):** Se MANTIENE la Hipótesis Nula. **No** hay diferencias estadísticas significativas en los tiempos entre eventos entre '{label_A}' y '{label_B}'.",
                            icon=":material/science:"
                        )
            else:
                st.error(
                    f"**Muestra insuficiente:** Se requieren más de 10 {etiqueta_sujeto} válidos en cada grupo (Grupo A: {len(grupo_A)}, Grupo B: {len(grupo_B)}).",
                    icon=":material/warning:"
                )

# MÓDULO 4: VISUALIZACIONES GRÁFICAS

with tab4:
    st.header(
        "Módulo 4: Visualizaciones Gráficas",
        icon=":material/bar_chart:",
        help="**Requisitos del módulo:**\n"
             "- **Top 10 Actividades:** Requiere únicamente las columnas base (`Case ID`, `Activity`, `timestamp`).\n"
             "- **Gráficos Comparativos:** Requieren haber mapeado una **Columna de agrupación opcional** en el Wizard del Módulo 1 con al menos 2 categorías."
    )

    #  BLINDAJE SI EL MÓDULO ESTÁ APAGADO O SIN DATOS 
    if not activar_mod4:
        st.warning("El Módulo 4 está desactivado. Puedes encenderlo desde la barra lateral.", icon=":material/pause_circle:")
    elif "df_clean" not in st.session_state:
        st.error("Debes completar la ingesta de datos en el Módulo 1 primero.", icon=":material/warning:")
    else:
        sns.set_theme(style="whitegrid", context="paper")

        df_vis = st.session_state['df_clean'].copy()
        df_vis['Sojourn_Time_sec'] = df_vis.groupby('Case ID')['timestamp'].diff(-1).dt.total_seconds().abs()
        df_vis_time = df_vis[df_vis['Sojourn_Time_sec'] < 900].copy()

        # SELECTOR DE GRÁFICAS 
        opciones_graficas = [
            "Top 10 Actividades más Frecuentes",
            "Boxplot: Tiempos de Permanencia",
            "Countplot: Volumen de Eventos",
            "Proporción de Interacciones (Pie Chart)"
        ]

        st.markdown("#### :material/dashboard: Panel de Visualización")
        graficas_seleccionadas = st.multiselect(
            "Selecciona qué gráficas deseas generar:",
            opciones_graficas,
            default=opciones_graficas[:2],
            help="Renderiza solo las gráficas necesarias para mejorar el rendimiento del dashboard."
        )
        st.divider()

        #FUNCIONES AUXILIARES PARA DESCARGA (PNG, SVG, CSV)
        import io

        def get_image_bytes(fig, fmt="png"):
            buf = io.BytesIO()
            if fmt == "png":
                fig.savefig(buf, format="png", bbox_inches="tight", dpi=300)
            else:
                fig.savefig(buf, format="svg", bbox_inches="tight")
            buf.seek(0)
            return buf.getvalue()

        def render_download_buttons(fig, df_export, base_name, key_prefix):
            col_b1, col_b2, col_b3 = st.columns(3)
            with col_b1:
                st.download_button(
                    label=":material/download: PNG",
                    data=get_image_bytes(fig, fmt="png"),
                    file_name=f"{base_name}.png",
                    mime="image/png",
                    key=f"{key_prefix}_png",
                    use_container_width=True
                )
            with col_b2:
                st.download_button(
                    label=":material/download: SVG",
                    data=get_image_bytes(fig, fmt="svg"),
                    file_name=f"{base_name}.svg",
                    mime="image/svg+xml",
                    key=f"{key_prefix}_svg",
                    use_container_width=True
                )
            with col_b3:
                # utf-8-sig conserva tildes y caracteres especiales al abrirlo en Excel
                csv_bytes = df_export.to_csv(index=False).encode("utf-8-sig")
                st.download_button(
                    label=":material/download: CSV",
                    data=csv_bytes,
                    file_name=f"{base_name}.csv",
                    mime="text/csv",
                    key=f"{key_prefix}_csv",
                    use_container_width=True
                )
            plt.close(fig)

        # --- GRÁFICA 1: TOP 10 ACTIVIDADES (No requiere agrupación) ---
        if "Top 10 Actividades más Frecuentes" in graficas_seleccionadas:
            st.subheader("1. Top 10 Actividades Más Frecuentes")
            st.write("Visión general de las acciones más repetidas en el registro de eventos.")

            top_acts = df_vis['Activity'].value_counts().nlargest(10).reset_index()
            top_acts.columns = ['Activity', 'Count']

            if not top_acts.empty:
                fig3, ax3 = plt.subplots(figsize=(10, 5))
                sns.barplot(
                    data=top_acts,
                    y='Activity',
                    x='Count',
                    hue='Activity',
                    ax=ax3,
                    palette="viridis",
                    legend=False
                )
                ax3.set_title("Top 10 Actividades / Verbos (Global)")
                ax3.set_xlabel("Frecuencia Absoluta (Eventos)")
                ax3.set_ylabel("Actividad")
                plt.tight_layout()

                st.pyplot(fig3)
                render_download_buttons(fig3, top_acts, "top_10_actividades", "btn_descarga_top10")
            else:
                st.error("No se han encontrado actividades válidas para graficar.", icon=":material/close:")
            st.divider()

        #PREPARACIÓN DE VARIABLE DE AGRUPACIÓN PARA EL RESTO DE GRÁFICOS
        col_agrupacion = st.session_state.get("col_agrupacion_generica")
        categorias_validas = df_vis['education'].dropna().unique() if col_agrupacion else []
        tiene_agrupacion_valida = (col_agrupacion is not None) and (len(categorias_validas) >= 2)

        graficas_agrupacion = [
            "Boxplot: Tiempos de Permanencia",
            "Countplot: Volumen de Eventos",
            "Proporción de Interacciones (Pie Chart)"
        ]

        if any(graf in graficas_seleccionadas for graf in graficas_agrupacion):
            if not col_agrupacion:
                st.error(
                    "**Estructura insuficiente:** Para visualizar Boxplots, Distribuciones o Proporciones debes regresar al Módulo 1 y mapear una Columna de Agrupación.",
                    icon=":material/close:"
                )
            elif not tiene_agrupacion_valida:
                st.error(
                    f"**Estructura inválida:** La columna `{col_agrupacion}` debe contener al menos 2 categorías distintas.",
                    icon=":material/close:"
                )
            else:
                mostrar_box = "Boxplot: Tiempos de Permanencia" in graficas_seleccionadas
                mostrar_count = "Countplot: Volumen de Eventos" in graficas_seleccionadas
                mostrar_pie = "Proporción de Interacciones (Pie Chart)" in graficas_seleccionadas

                if mostrar_box or mostrar_count:
                    col_v1, col_v2 = st.columns(2)

                    
                    if mostrar_box:
                        with col_v1:
                            st.subheader(f"2. Tiempos de Permanencia por {col_agrupacion}")
                            st.write("Distribución de *Sojourn Times*.")

                            top_cats = df_vis_time['education'].value_counts().nlargest(6).index
                            df_box_gen = df_vis_time[df_vis_time['education'].isin(top_cats)].copy()

                            # PUNTO 8: Ejes de tiempo dinámicos
                            media_global = df_box_gen['Sojourn_Time_sec'].mean()
                            if media_global > 3600:
                                df_box_gen['Tiempo_Plot'] = df_box_gen['Sojourn_Time_sec'] / 3600
                                unidad = "Horas"
                            elif media_global > 60:
                                df_box_gen['Tiempo_Plot'] = df_box_gen['Sojourn_Time_sec'] / 60
                                unidad = "Minutos"
                            else:
                                df_box_gen['Tiempo_Plot'] = df_box_gen['Sojourn_Time_sec']
                                unidad = "Segundos"

                            if not df_box_gen.empty:
                                fig1, ax1 = plt.subplots(figsize=(6, 5))
                                sns.boxplot(
                                    data=df_box_gen,
                                    x='education',
                                    y='Tiempo_Plot',
                                    hue='education',
                                    ax=ax1,
                                    palette="Set2",
                                    legend=False
                                )
                                ax1.set_title(f"Tiempos de Permanencia por {col_agrupacion}")
                                ax1.set_ylabel(unidad)
                                ax1.set_xlabel(col_agrupacion)
                                ax1.tick_params(axis='x', rotation=25)

                                q95 = df_box_gen['Tiempo_Plot'].quantile(0.95)
                                if pd.notna(q95) and q95 > 0:
                                    ax1.set_ylim(0, q95 * 1.2)

                                plt.tight_layout()
                                st.pyplot(fig1)

                                df_box_csv = df_box_gen[['education', 'Tiempo_Plot']].rename(
                                    columns={'education': col_agrupacion, 'Tiempo_Plot': f'Tiempo ({unidad})'}
                                )
                                render_download_buttons(fig1, df_box_csv, "boxplot_tiempos", "btn_descarga_boxplot")
                            else:
                                st.error("Datos insuficientes para calcular tiempos de permanencia.", icon=":material/close:")

                    #  COUNTPLOT DE VOLUMEN
                    if mostrar_count:
                        with col_v2:
                            st.subheader(f"3. Volumen de Eventos por {col_agrupacion}")
                            st.write("Cantidad de registros totales analizados.")

                            top_cats_count = df_vis['education'].value_counts().nlargest(6).index
                            df_count_gen = df_vis[df_vis['education'].isin(top_cats_count)]

                            fig2, ax2 = plt.subplots(figsize=(6, 5))
                            sns.countplot(
                                data=df_count_gen,
                                x='education',
                                hue='education',
                                ax=ax2,
                                palette="Pastel1",
                                order=top_cats_count,
                                legend=False
                            )
                            ax2.set_title(f"Volumen de Eventos por {col_agrupacion}")
                            ax2.set_ylabel("Número de Eventos")
                            ax2.set_xlabel(col_agrupacion)
                            ax2.tick_params(axis='x', rotation=25)

                            plt.tight_layout()
                            st.pyplot(fig2)

                            df_count_csv = (
                                df_count_gen['education']
                                .value_counts()
                                .reindex(top_cats_count)
                                .reset_index()
                            )
                            df_count_csv.columns = [col_agrupacion, 'Numero_Eventos']
                            render_download_buttons(fig2, df_count_csv, "volumen_eventos", "btn_descarga_countplot")

                    if mostrar_pie:
                        st.divider()

                # PIE CHART DE PROPORCIÓN 
                if mostrar_pie:
                    st.subheader(f"4. Proporción de Interacciones por {col_agrupacion}")
                    st.write("Reparto porcentual de eventos en el registro.")

                    cat_counts = df_vis['education'].value_counts().nlargest(6)
                    total_cat = cat_counts.sum()
                    etiquetas_leyenda = [
                        f"{cat} ({(val / total_cat) * 100:.2f}%)"
                        for cat, val in cat_counts.items()
                    ]

                    fig4, ax4 = plt.subplots(figsize=(7, 4))
                    colores_pastel = sns.color_palette("Set2")[0:len(cat_counts)]

                    wedges, _ = ax4.pie(
                        cat_counts,
                        labels=None,
                        startangle=90,
                        colors=colores_pastel,
                        wedgeprops={'edgecolor': 'white', 'linewidth': 1.5}
                    )

                    ax4.legend(
                        wedges,
                        etiquetas_leyenda,
                        title=col_agrupacion,
                        loc="center left",
                        bbox_to_anchor=(1.02, 0.5),
                        frameon=False,
                        fontsize=9.5,
                        title_fontsize=10
                    )

                    ax4.set_title(f"Proporción por {col_agrupacion}", fontsize=12)
                    ax4.axis("equal")
                    plt.tight_layout()

                    st.pyplot(fig4, use_container_width=False)

                    df_pie_csv = pd.DataFrame({
                        col_agrupacion: cat_counts.index,
                        'Eventos': cat_counts.values,
                        'Porcentaje (%)': ((cat_counts.values / total_cat) * 100).round(2)
                    })
                    render_download_buttons(fig4, df_pie_csv, "proporcion_interacciones", "btn_descarga_pie")