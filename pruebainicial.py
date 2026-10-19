import streamlit as st
import pandas as pd
from sqlalchemy import create_engine
import pm4py

# ============================================================
# 1. CONFIGURACIÓN DE PÁGINA
# ============================================================

st.set_page_config(
    page_title="Process Mining App Inventor",
    layout="wide"
)


# ============================================================
# 2. MOTOR DE BASE DE DATOS
# ============================================================

@st.cache_resource
def init_connection():
    URI = (
        'postgresql://neondb_owner:npg_Ovsjdyw9xr3e@'
        'ep-silent-meadow-anssrw12.c-6.us-east-1.aws.neon.tech/'
        'neondb?sslmode=require'
    )

    return create_engine(URI)


engine = init_connection()


# ============================================================
# 3. PANEL LATERAL
# ============================================================

st.sidebar.title("Panel de Control")
st.sidebar.write("Configuración analítica y filtros")


# ============================================================
# 4. TÍTULO PRINCIPAL
# ============================================================

st.title(
    "Análisis del Comportamiento en MIT App Inventor "
    "mediante Process Mining"
)


# ============================================================
# 5. NAVEGACIÓN POR PESTAÑAS
# ============================================================

tab1, tab2, tab3 = st.tabs([
    "1. Ingesta y Preprocesado",
    "2. Minería de Procesos (DFG)",
    "3. Análisis de Rendimiento (Sojourn Times)"
])


# ============================================================
# TAB 1 — INGESTA Y PREPROCESADO
# ============================================================

with tab1:

    st.header("Módulo 1: Ingesta, Limpieza y Estructuración")

    st.info(
        "Ejecución de RF-PRE-01 a RF-PRE-04: Ingesta, "
        "anonimización, filtrado de ruido (1s), agrupamiento "
        "de sesiones (30m) y segmentación multiespacial/cohortes."
    )

    try:

        with st.spinner("Procesando pipeline analítico..."):

            # ====================================================
            # 1. CONSULTA SQL UNIFICADA
            # ====================================================

            query = """
                SELECT 
                    a.time AS timestamp,
                    a.name AS verb,
                    a.workspace AS workspace_raw,
                    u.iduser AS original_actor_id,
                    u.*,
                    e.type AS object_type
                FROM action a
                JOIN "user" u 
                    ON a.user_iduser = u.iduser
                JOIN element e 
                    ON a.element_idelement = e.idelement
            """

            df_raw = pd.read_sql(query, engine)

            # Eliminamos columnas duplicadas
            # por si u.* trae iduser repetido
            df_raw = df_raw.loc[
                :,
                ~df_raw.columns.duplicated()
            ].copy()


            # ====================================================
            # 2. ANONIMIZACIÓN Y ESTANDARIZACIÓN
            # ====================================================

            # Case ID inicial basado en el usuario
            df_raw['Case ID'] = (
                'USR_' +
                df_raw['original_actor_id']
                .astype(str)
                .str.zfill(2)
            )

            # Actividad normalizada
            df_raw['Activity'] = (
                '[' +
                df_raw['object_type'].astype(str) +
                '] ' +
                df_raw['verb'].astype(str)
            )

            df_raw['Activity'] = (
                df_raw['Activity']
                .str.strip()
            )

            # Normalización del espacio de trabajo
            df_raw['Workspace'] = (
                df_raw['workspace_raw']
                .astype(str)
                .str.strip()
            )


            # ====================================================
            # 3. CONVERSIÓN TEMPORAL
            # ====================================================

            try:

                df_raw['timestamp'] = pd.to_datetime(
                    df_raw['timestamp'],
                    unit='ms'
                )

            except (ValueError, TypeError):

                df_raw['timestamp'] = pd.to_datetime(
                    df_raw['timestamp'],
                    errors='coerce'
                )


            # Eliminamos timestamps inválidos
            df_raw = df_raw.dropna(
                subset=['timestamp']
            ).copy()


            # ====================================================
            # 4. ORDENACIÓN CRONOLÓGICA
            # ====================================================

            df_raw = df_raw.sort_values(
                by=['Case ID', 'timestamp']
            ).reset_index(drop=True)

            total_crudo = len(df_raw)


            # ====================================================
            # 5. RF-PRE-02 — FILTRADO DE RUIDO
            # ====================================================

            df_raw['time_diff_sec'] = (
                df_raw
                .groupby('Case ID')['timestamp']
                .diff()
                .dt.total_seconds()
            )

            actividad_anterior = (
                df_raw
                .groupby('Case ID')['Activity']
                .shift(1)
            )

            es_ruido = (
                (df_raw['Activity'] == actividad_anterior)
                &
                (df_raw['time_diff_sec'] <= 1.0)
            )

            df_clean = df_raw[
                ~es_ruido
            ].copy()

            df_clean = df_clean.drop(
                columns=['time_diff_sec']
            ).reset_index(drop=True)

            total_limpio = len(df_clean)

            ruido_eliminado = (
                total_crudo -
                total_limpio
            )


            # ====================================================
            # 6. RF-PRE-03 — AGRUPACIÓN DE SESIONES
            # ====================================================

            df_clean['time_diff_sec'] = (
                df_clean
                .groupby('Case ID')['timestamp']
                .diff()
                .dt.total_seconds()
            )

            es_nueva_sesion = (
                (df_clean['time_diff_sec'] > 1800)
                |
                (df_clean['time_diff_sec'].isna())
            )

            df_clean['session_num'] = (
                es_nueva_sesion
                .groupby(df_clean['Case ID'])
                .cumsum()
            )

            # Case ID definitivo
            df_clean['Case ID'] = (
                df_clean['Case ID'] +
                '_S' +
                df_clean['session_num'].astype(str)
            )


            # ====================================================
            # MÉTRICAS GLOBALES
            # ====================================================

            total_sesiones = (
                df_clean['Case ID'].nunique()
            )

            total_usuarios = (
                df_clean['original_actor_id'].nunique()
            )


            # ====================================================
            # RESULTADOS GENERALES
            # ====================================================

            st.success(
                "Pipeline de preprocesamiento ejecutado correctamente."
            )

            col1, col2, col3, col4, col5 = st.columns(5)

            col1.metric(
                "Trazas en crudo",
                total_crudo
            )

            col2.metric(
                "Ruido filtrado (1s)",
                f"- {ruido_eliminado}"
            )

            col3.metric(
                "Eventos útiles",
                total_limpio
            )

            col4.metric(
                "Usuarios únicos",
                total_usuarios
            )

            col5.metric(
                "Sesiones (Casos)",
                total_sesiones
            )


            # ====================================================
            # RF-PRE-04 — SEGMENTACIÓN DE TRAZAS
            # ====================================================

            st.divider()

            st.subheader(
                "Segmentación de Trazas (RF-PRE-04)"
            )


            # ====================================================
            # A. SEGMENTACIÓN POR ESPACIO DE TRABAJO
            # ====================================================

            df_clean['Workspace'] = (
                df_clean['workspace_raw']
                .astype(str)
                .str.strip()
            )

            df_designer = df_clean[
                df_clean['Workspace']
                .str.contains(
                    'Designer',
                    case=False,
                    na=False
                )
            ].copy()

            df_blocks = df_clean[
                df_clean['Workspace']
                .str.contains(
                    'Block',
                    case=False,
                    na=False
                )
            ].copy()


            col_ws1, col_ws2 = st.columns(2)

            col_ws1.metric(
                "📐 Espacio: Designer",
                f"{len(df_designer)} eventos",
                f"{df_designer['Case ID'].nunique()} sesiones"
            )

            col_ws2.metric(
                "🧩 Espacio: Blocks",
                f"{len(df_blocks)} eventos",
                f"{df_blocks['Case ID'].nunique()} sesiones"
            )


            # ====================================================
            # B. SEGMENTACIÓN POR COHORTES FORMATIVAS
            # ====================================================

            df_clean['education'] = (
                df_clean['education']
                .astype(str)
                .str.strip()
            )


            # Cohorte High School
            df_high_school = df_clean[
                df_clean['education'] ==
                'High school degree'
            ].copy()


            # Cohorte University
            df_university = df_clean[
                df_clean['education'] ==
                'University degree'
            ].copy()


            # Otras categorías educativas
            df_other_education = df_clean[
                ~df_clean['education'].isin([
                    'High school degree',
                    'University degree'
                ])
            ].copy()


            # ====================================================
            # CÁLCULO DE SESIONES
            # ====================================================

            hs_sesiones = (
                df_high_school['Case ID'].nunique()
            )

            uni_sesiones = (
                df_university['Case ID'].nunique()
            )

            other_sesiones = (
                df_other_education['Case ID'].nunique()
            )


            # ====================================================
            # CÁLCULO DE EVENTOS POR SESIÓN
            # ====================================================

            hs_eventos_sesion = (
                len(df_high_school) / hs_sesiones
                if hs_sesiones > 0
                else 0
            )

            uni_eventos_sesion = (
                len(df_university) / uni_sesiones
                if uni_sesiones > 0
                else 0
            )

            other_eventos_sesion = (
                len(df_other_education) / other_sesiones
                if other_sesiones > 0
                else 0
            )


            # ====================================================
            # MÉTRICAS DE COHORTES
            # ====================================================

            col_ch1, col_ch2, col_ch3 = st.columns(3)

            col_ch1.metric(
                "🎓 Cohorte: High School",
                f"{len(df_high_school)} eventos",
                f"{hs_sesiones} sesiones"
            )

            col_ch2.metric(
                "🏛️ Cohorte: University",
                f"{len(df_university)} eventos",
                f"{uni_sesiones} sesiones"
            )

            col_ch3.metric(
                "📚 Otras / No especificado",
                f"{len(df_other_education)} eventos",
                f"{other_sesiones} sesiones"
            )


            # ====================================================
            # EVENTOS POR SESIÓN
            # ====================================================

            st.caption(
                f"**Eventos por sesión:** "
                f"High School: {hs_eventos_sesion:.1f}  |  "
                f"University: {uni_eventos_sesion:.1f}  |  "
                f"Otras: {other_eventos_sesion:.1f}"
            )


            # ====================================================
            # TABLA RESUMEN DE COHORTES
            # ====================================================

            st.subheader(
                "Resumen de las cohortes educativas"
            )

            resumen_cohortes = (
                df_clean
                .groupby('education')
                .agg(
                    Eventos=('Activity', 'count'),
                    Usuarios=(
                        'original_actor_id',
                        'nunique'
                    ),
                    Sesiones=(
                        'Case ID',
                        'nunique'
                    )
                )
                .reset_index()
            )


            # Eventos por sesión
            resumen_cohortes[
                'Eventos por sesión'
            ] = (
                resumen_cohortes['Eventos'] /
                resumen_cohortes['Sesiones']
            ).round(1)


            st.dataframe(
                resumen_cohortes,
                use_container_width=True
            )


            # ====================================================
            # PERSISTENCIA EN SESSION STATE
            # ====================================================

            st.session_state['df_clean'] = df_clean

            st.session_state['df_designer'] = (
                df_designer
            )

            st.session_state['df_blocks'] = (
                df_blocks
            )

            st.session_state['df_high_school'] = (
                df_high_school
            )

            st.session_state['df_university'] = (
                df_university
            )

            st.session_state['df_other_education'] = (
                df_other_education
            )


    except Exception as e:

        st.error(
            f"Error crítico en el pipeline de datos: {e}"
        )


# ============================================================
# TAB 2 — MINERÍA DE PROCESOS
# ============================================================
with tab2:
    st.header("Módulo 2: Descubrimiento de Procesos (DFG)")
    
    # Comprobamos que el preprocesamiento haya finalizado y los datos existan
    if 'df_clean' not in st.session_state:
        st.warning("⚠️ Debes completar la ingesta de datos en la Pestaña 1 primero.")
    else:
        st.info("Generación de grafos topológicos comparativos con PM4Py.")
        
        # Filtros de abstracción en la barra lateral para el Analista (RF-DIS-02)
        st.sidebar.markdown("---")
        st.sidebar.subheader("Filtros de Minería (DFG)")
        slider_acts = st.sidebar.slider("Frecuencia de Actividades (%)", 0.0, 1.0, 0.20, 0.05)
        slider_paths = st.sidebar.slider("Frecuencia de Transiciones (%)", 0.0, 1.0, 0.20, 0.05)
        
        # Recuperamos los logs de memoria
        log_hs = st.session_state['df_high_school'].copy()
        log_uni = st.session_state['df_university'].copy()
        
        # Función auxiliar para generar el grafo
        def generar_grafo_dfg(df_log, titulo):
            if df_log.empty:
                return None
            
            # Formateamos para que PM4Py lo lea correctamente
            df_log = pm4py.format_dataframe(
                df_log, 
                case_id='Case ID', 
                activity_key='Activity', 
                timestamp_key='timestamp'
            )
            
            # Descubrimiento del grafo heurístico (DFG)
            dfg, start_activities, end_activities = pm4py.discover_dfg(df_log)
            
            # Aplicamos los filtros de ruido/abstracción definidos en la barra
            dfg_filtrado, sa_filt, ea_filt = pm4py.filter_dfg(
                dfg, 
                start_activities, 
                end_activities, 
                activity_threshold=slider_acts, 
                paths_threshold=slider_paths
            )
            
            # Renderizamos la imagen en memoria
            gviz = pm4py.view_dfg(dfg_filtrado, sa_filt, ea_filt, format='png', show_image=False)
            return gviz
        
        col_g1, col_g2 = st.columns(2)
        
        with col_g1:
            st.subheader("Cohorte: High School")
            with st.spinner("Descubriendo grafo..."):
                grafo_hs = generar_grafo_dfg(log_hs, "High School")
                if grafo_hs:
                    # Streamlit puede mostrar objetos Graphviz directamente
                    st.graphviz_chart(grafo_hs.source)
                else:
                    st.write("No hay suficientes datos.")
                    
        with col_g2:
            st.subheader("Cohorte: University")
            with st.spinner("Descubriendo grafo..."):
                grafo_uni = generar_grafo_dfg(log_uni, "University")
                if grafo_uni:
                    st.graphviz_chart(grafo_uni.source)
                else:
                    st.write("No hay suficientes datos.")


# ============================================================
# TAB 3 — ANÁLISIS DE RENDIMIENTO
# ============================================================

with tab3:

    st.header(
        "Módulo 3: Análisis de Rendimiento y Estadística"
    )

    st.info(
        "Cálculo de Sojourn Times y contrastes "
        "estadísticos (SciPy)."
    )