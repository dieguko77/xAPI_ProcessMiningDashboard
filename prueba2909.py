
import streamlit as st
import pandas as pd
from sqlalchemy import create_engine
import pm4py
from pm4py.visualization.dfg import visualizer as dfg_visualizer
from scipy import stats
import matplotlib.pyplot as plt
import seaborn as sns

# CONFIGURACIÓN
st.set_page_config(page_title="Process Mining App Inventor", layout="wide")

@st.cache_resource
def init_connection():
    URI = (
        "postgresql://neondb_owner:npg_Ovsjdyw9xr3e@"
        "ep-silent-meadow-anssrw12.c-6.us-east-1.aws.neon.tech/"
        "neondb?sslmode=require"
    )
    return create_engine(URI)

engine = init_connection()

st.sidebar.title("Panel de Control")
st.sidebar.write("Configuración analítica y filtros")
st.title("Análisis del Comportamiento en MIT App Inventor mediante Process Mining")

tab1, tab2, tab3, tab4 = st.tabs([
    "1. Ingesta y Preprocesado",
    "2. Minería de Procesos (DFG)",
    "3. Análisis de Rendimiento (Sojourn Times)",
    "4. Gráficas ilustrativas"
])


# TAB 1 - INGESTA Y PREPROCESADO


with tab1:
    st.header("Módulo 1: Ingesta, Limpieza y Estructuración")
    st.info(
        "RF-PRE-01 a RF-PRE-04: ingesta, anonimización, filtrado "
        "de ruido, agrupamiento de sesiones y segmentación."
    )

    try:
        with st.spinner("Procesando pipeline analítico..."):
            query = """
                SELECT a.time AS timestamp, a.name AS verb,
                       a.workspace AS workspace_raw,
                       u.iduser AS original_actor_id, u.*,
                       e.type AS object_type
                FROM action a
                JOIN "user" u ON a.user_iduser = u.iduser
                JOIN element e ON a.element_idelement = e.idelement
            """

            df_raw = pd.read_sql(query, engine)
            df_raw = df_raw.loc[:, ~df_raw.columns.duplicated()].copy()

            # Estandarización
            df_raw["Case ID"] = (
                "USR_" + df_raw["original_actor_id"].astype(str).str.zfill(2)
            )
            df_raw["Activity"] = (
                "[" + df_raw["object_type"].astype(str) + "] "
                + df_raw["verb"].astype(str)
            ).str.strip()
            df_raw["Workspace"] = df_raw["workspace_raw"].astype(str).str.strip()

            # Timestamp
            try:
                df_raw["timestamp"] = pd.to_datetime(
                    df_raw["timestamp"], unit="ms"
                )
            except (ValueError, TypeError):
                df_raw["timestamp"] = pd.to_datetime(
                    df_raw["timestamp"], errors="coerce"
                )

            df_raw = df_raw.dropna(subset=["timestamp"])
            df_raw = df_raw.sort_values(
                ["Case ID", "timestamp"]
            ).reset_index(drop=True)

            total_crudo = len(df_raw)

            # Filtrado de ruido <= 1 segundo
            df_raw["time_diff_sec"] = (
                df_raw.groupby("Case ID")["timestamp"]
                .diff().dt.total_seconds()
            )
            actividad_anterior = (
                df_raw.groupby("Case ID")["Activity"].shift(1)
            )
            es_ruido = (
                (df_raw["Activity"] == actividad_anterior)
                & (df_raw["time_diff_sec"] <= 1)
            )

            df_clean = df_raw[~es_ruido].copy()
            df_clean.drop(columns="time_diff_sec", inplace=True)
            ruido_eliminado = total_crudo - len(df_clean)

            # Sesiones: separación > 30 minutos
            df_clean["time_diff_sec"] = (
                df_clean.groupby("Case ID")["timestamp"]
                .diff().dt.total_seconds()
            )
            nueva_sesion = (
                (df_clean["time_diff_sec"] > 1800)
                | df_clean["time_diff_sec"].isna()
            )
            df_clean["session_num"] = (
                nueva_sesion.groupby(df_clean["Case ID"]).cumsum()
            )
            df_clean["Case ID"] = (
                df_clean["Case ID"]
                + "_S"
                + df_clean["session_num"].astype(str)
            )

            total_limpio = len(df_clean)
            total_sesiones = df_clean["Case ID"].nunique()
            total_usuarios = df_clean["original_actor_id"].nunique()

            st.success("Pipeline de preprocesamiento ejecutado correctamente.")

            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Trazas en crudo", total_crudo)
            c2.metric("Ruido filtrado (1s)", f"- {ruido_eliminado}")
            c3.metric("Eventos útiles", total_limpio)
            c4.metric("Usuarios únicos", total_usuarios)
            c5.metric("Sesiones (Casos)", total_sesiones)

            # Segmentación
            st.divider()
            st.subheader("Segmentación de Trazas (RF-PRE-04)")

            df_clean["Workspace"] = df_clean["workspace_raw"].astype(str).str.strip()

            df_designer = df_clean[
                df_clean["Workspace"].str.contains(
                    "Designer", case=False, na=False
                )
            ].copy()

            df_blocks = df_clean[
                df_clean["Workspace"].str.contains(
                    "Block", case=False, na=False
                )
            ].copy()

            c1, c2 = st.columns(2)
            c1.metric(
                "📐 Espacio: Designer",
                f"{len(df_designer)} eventos",
                f"{df_designer['Case ID'].nunique()} sesiones"
            )
            c2.metric(
                "🧩 Espacio: Blocks",
                f"{len(df_blocks)} eventos",
                f"{df_blocks['Case ID'].nunique()} sesiones"
            )

            # Cohortes
            df_clean["education"] = df_clean["education"].astype(str).str.strip()

            df_high_school = df_clean[
                df_clean["education"] == "High school degree"
            ].copy()

            df_university = df_clean[
                df_clean["education"] == "University degree"
            ].copy()

            df_other_education = df_clean[
                ~df_clean["education"].isin([
                    "High school degree",
                    "University degree"
                ])
            ].copy()

            hs_sesiones = df_high_school["Case ID"].nunique()
            uni_sesiones = df_university["Case ID"].nunique()
            other_sesiones = df_other_education["Case ID"].nunique()

            hs_eps = len(df_high_school) / hs_sesiones if hs_sesiones else 0
            uni_eps = len(df_university) / uni_sesiones if uni_sesiones else 0
            other_eps = (
                len(df_other_education) / other_sesiones
                if other_sesiones else 0
            )

            c1, c2, c3 = st.columns(3)
            c1.metric(
                "🎓 High School",
                f"{len(df_high_school)} eventos",
                f"{hs_sesiones} sesiones"
            )
            c2.metric(
                "🏛️ University",
                f"{len(df_university)} eventos",
                f"{uni_sesiones} sesiones"
            )
            c3.metric(
                "📚 Otras / No especificado",
                f"{len(df_other_education)} eventos",
                f"{other_sesiones} sesiones"
            )

            st.caption(
                f"Eventos por sesión → High School: {hs_eps:.1f} | "
                f"University: {uni_eps:.1f} | Otras: {other_eps:.1f}"
            )

            # Tabla resumen
            resumen = (
                df_clean.groupby("education")
                .agg(
                    Eventos=("Activity", "count"),
                    Usuarios=("original_actor_id", "nunique"),
                    Sesiones=("Case ID", "nunique")
                )
                .reset_index()
            )
            resumen["Eventos por sesión"] = (
                resumen["Eventos"] / resumen["Sesiones"]
            ).round(1)

            st.dataframe(resumen, width='stretch')

            # Session State
            st.session_state["df_clean"] = df_clean
            st.session_state["df_designer"] = df_designer
            st.session_state["df_blocks"] = df_blocks
            st.session_state["df_high_school"] = df_high_school
            st.session_state["df_university"] = df_university
            st.session_state["df_other_education"] = df_other_education

    except Exception as e:
        st.error(f"Error crítico en el pipeline de datos: {e}")



# TAB 2 - DFG


with tab2:
    st.header("Módulo 2: Descubrimiento de Procesos (DFG)")

    if "df_clean" not in st.session_state:
        st.warning("⚠️ Debes completar la ingesta de datos en la Pestaña 1.")
    else:
        st.info("Generación de Directly-Follows Graphs mediante PM4Py.")

        st.sidebar.markdown("---")
        st.sidebar.subheader("Filtros de Minería")

        slider_acts = st.sidebar.slider(
            "Frecuencia mínima de Actividades (%)",
            0.0, 1.0, 0.20, 0.05
        )
        slider_paths = st.sidebar.slider(
            "Frecuencia mínima de Transiciones (%)",
            0.0, 1.0, 0.20, 0.05
        )

        def generar_grafo_dfg(df_log):
            if df_log.empty:
                return None

            df_log = df_log[
                ["Case ID", "Activity", "timestamp"]
            ].copy()

            df_log = pm4py.format_dataframe(
                df_log,
                case_id="Case ID",
                activity_key="Activity",
                timestamp_key="timestamp"
            )

            dfg, start, end = pm4py.discover_dfg(df_log)

            if not dfg:
                return None

            # Frecuencia de actividades
            actividad_freq = {}
            for (a, b), freq in dfg.items():
                actividad_freq[a] = actividad_freq.get(a, 0) + freq
                actividad_freq[b] = actividad_freq.get(b, 0) + freq

            max_act = max(actividad_freq.values())
            umbral_act = max_act * slider_acts

            actividades_validas = {
                a for a, f in actividad_freq.items()
                if f >= umbral_act
            }

            # Frecuencia de transiciones
            max_path = max(dfg.values())
            umbral_path = max_path * slider_paths

            dfg_filtrado = {
                (a, b): f
                for (a, b), f in dfg.items()
                if (
                    a in actividades_validas
                    and b in actividades_validas
                    and f >= umbral_path
                )
            }

            if not dfg_filtrado:
                return None

            # 1. Extraemos SOLO las actividades que han sobrevivido y tienen flechas
            nodos_supervivientes = set(
                [arco[0] for arco in dfg_filtrado.keys()] + 
                [arco[1] for arco in dfg_filtrado.keys()]
            )

            # 2. Comprobamos los inicios y fines contra los supervivientes reales
            start_filtrado = {
                a: f for a, f in start.items()
                if a in nodos_supervivientes
            }
            end_filtrado = {
                a: f for a, f in end.items()
                if a in nodos_supervivientes
            }

            return dfg_visualizer.apply(
                dfg_filtrado,
                parameters={
                    dfg_visualizer.Variants.FREQUENCY.value.Parameters.FORMAT: "png",
                    dfg_visualizer.Variants.FREQUENCY.value.Parameters.START_ACTIVITIES: start_filtrado,
                    dfg_visualizer.Variants.FREQUENCY.value.Parameters.END_ACTIVITIES: end_filtrado
                }
            )

            return dfg_visualizer.apply(
                dfg_filtrado,
                parameters={
                    dfg_visualizer.Variants.FREQUENCY.value.Parameters.FORMAT: "png",
                    dfg_visualizer.Variants.FREQUENCY.value.Parameters.START_ACTIVITIES: start_filtrado,
                    dfg_visualizer.Variants.FREQUENCY.value.Parameters.END_ACTIVITIES: end_filtrado
                }
            )

        log_hs = st.session_state["df_high_school"]
        log_uni = st.session_state["df_university"]

        c1, c2 = st.columns(2)

        with c1:
            st.subheader("🎓 High School")
            with st.spinner("Generando DFG..."):
                grafo_hs = generar_grafo_dfg(log_hs)
                if grafo_hs:
                    st.graphviz_chart(grafo_hs.source)
                else:
                    st.warning("No hay datos suficientes con estos filtros.")

        with c2:
            st.subheader("🏛️ University")
            with st.spinner("Generando DFG..."):
                grafo_uni = generar_grafo_dfg(log_uni)
                if grafo_uni:
                    st.graphviz_chart(grafo_uni.source)
                else:
                    st.warning("No hay datos suficientes con estos filtros.")



# TAB 3 - SOJOURN TIMES Y ESTADÍSTICA


with tab3:
    st.header("Módulo 3: Análisis de Rendimiento y Estadística")
    
    if "df_clean" not in st.session_state:
        st.warning("⚠️ Debes completar la ingesta de datos en la Pestaña 1.")
    else:
        st.info("Cálculo de Sojourn Times y validación de hipótesis (SciPy).")
        
        # 1. Recuperamos el DataFrame completo y calculamos Sojourn Times
        df_stats = st.session_state["df_clean"].copy()
        
        # El Sojourn Time es la diferencia de tiempo hasta el *siguiente* evento
        df_stats['Sojourn_Time_sec'] = df_stats.groupby('Case ID')['timestamp'].diff(-1).dt.total_seconds().abs()
        
        # Eliminamos el último evento de cada sesión (no tiene "tiempo hasta el siguiente")
        df_stats = df_stats.dropna(subset=['Sojourn_Time_sec'])
        
        # Filtramos anomalías temporales extremas (ej. pausas > 15 min en medio de una sesión activa)
        df_stats = df_stats[df_stats['Sojourn_Time_sec'] < 900]

        st.subheader("1. Análisis de Cuellos de Botella (Sojourn Times)")
        
        # Selector de la variable independiente (Categoría a contrastar)
        variable_contraste = st.selectbox(
            "Selecciona la dimensión de análisis para el contraste:",
            ("Cohorte Formativa (High School vs University)", "Espacio de Trabajo (Designer vs Blocks)")
        )
        
        # 2. Preparamos los dos grupos de datos según la selección
        if variable_contraste == "Cohorte Formativa (High School vs University)":
            grupo_A = df_stats[df_stats['education'] == 'High school degree']['Sojourn_Time_sec']
            grupo_B = df_stats[df_stats['education'] == 'University degree']['Sojourn_Time_sec']
            label_A, label_B = "High School", "University"
        else:
            grupo_A = df_stats[df_stats['Workspace'].str.contains('Designer', case=False, na=False)]['Sojourn_Time_sec']
            grupo_B = df_stats[df_stats['Workspace'].str.contains('Block', case=False, na=False)]['Sojourn_Time_sec']
            label_A, label_B = "Designer", "Blocks"
            
        # Resumen descriptivo
        col_st1, col_st2 = st.columns(2)
        col_st1.metric(f"Mediana tiempo ({label_A})", f"{grupo_A.median():.2f} s")
        col_st2.metric(f"Mediana tiempo ({label_B})", f"{grupo_B.median():.2f} s")
        
        # 3. Validación Estadística (RF-ANA-02 y RF-ANA-03)
        st.subheader("2. Contraste de Hipótesis Estadísticas (SciPy)")
        
        if len(grupo_A) > 10 and len(grupo_B) > 10:
            with st.spinner("Calculando test estadísticos..."):
                
                # Test de Normalidad (Shapiro-Wilk). Tomamos una muestra max 5000 por limitación del test
                stat_shapiro_A, p_shapiro_A = stats.shapiro(grupo_A.sample(min(len(grupo_A), 5000)))
                stat_shapiro_B, p_shapiro_B = stats.shapiro(grupo_B.sample(min(len(grupo_B), 5000)))
                
                is_normal = (p_shapiro_A > 0.05) and (p_shapiro_B > 0.05)
                
                # Test de Contraste
                if is_normal:
                    test_name = "T-Student (Paramétrico)"
                    stat_test, p_test = stats.ttest_ind(grupo_A, grupo_B, equal_var=False)
                else:
                    test_name = "Mann-Whitney U (No Paramétrico)"
                    stat_test, p_test = stats.mannwhitneyu(grupo_A, grupo_B, alternative='two-sided')
                
                # Resultados
                st.markdown(f"**Verificación de Supuestos (Shapiro-Wilk):** Los datos **{'SÍ' if is_normal else 'NO'}** siguen una distribución normal.")
                st.markdown(f"**Prueba Seleccionada:** {test_name}")
                st.markdown(f"**P-Valor resultante:** `{p_test:.5f}`")
                
                if p_test < 0.05:
                    st.success(f"**Conclusión (α=0.05):** Se RECHAZA la Hipótesis Nula. Existen diferencias **estadísticamente significativas** en los tiempos de permanencia entre '{label_A}' y '{label_B}'.")
                else:
                    st.info(f"**Conclusión (α=0.05):** Se MANTIENE la Hipótesis Nula. **No** hay diferencias estadísticas significativas en los tiempos de permanencia entre '{label_A}' y '{label_B}'.")
        else:
            st.warning("No hay suficientes datos para ejecutar los test estadísticos.")

# TAB 4 - VISUALIZACIONES PARA LA MEMORIA


with tab4:
    st.header("Módulo 4: Exportación de Gráficos (TFM)")
    st.info("Gráficos con formato académico. Haz clic derecho sobre ellos y selecciona 'Guardar imagen como...' para insertarlos en tu memoria.")
    
    if "df_clean" not in st.session_state:
        st.warning("⚠️ Debes completar la ingesta de datos en la Pestaña 1.")
    else:
        # Configurar el estilo visual académico de Seaborn
        sns.set_theme(style="whitegrid", context="paper")
        
        # Recuperamos datos y recalculamos tiempos
        df_vis = st.session_state['df_clean'].copy()
        df_vis['Sojourn_Time_sec'] = df_vis.groupby('Case ID')['timestamp'].diff(-1).dt.total_seconds().abs()
        df_vis_time = df_vis[df_vis['Sojourn_Time_sec'] < 900].copy() # Filtramos pausas > 15 min
        
        col_v1, col_v2 = st.columns(2)
        
        with col_v1:
            st.subheader("1. Esfuerzo Cognitivo (Boxplot)")
            st.write("Justificación visual del Test Mann-Whitney (Designer vs Blocks)")
            
            fig1, ax1 = plt.subplots(figsize=(6, 5))
            # Normalizar los nombres de los entornos
            df_ws = df_vis_time[df_vis_time['Workspace'].str.contains('Designer|Block', case=False, na=False)].copy()
            df_ws['Workspace_Norm'] = df_ws['Workspace'].apply(lambda x: 'Designer' if 'designer' in str(x).lower() else 'Blocks')
            
            sns.boxplot(data=df_ws, x='Workspace_Norm', y='Sojourn_Time_sec', ax=ax1, palette="Set2")
            ax1.set_title("Distribución de Tiempos de Permanencia (Sojourn Times)")
            ax1.set_ylabel("Segundos")
            ax1.set_xlabel("Entorno de Trabajo")
            # Hacemos zoom en el eje Y (0 a 100 segundos) para que la diferencia de medianas sea muy visible
            ax1.set_ylim(0, 100) 
            st.pyplot(fig1)
            
        with col_v2:
            st.subheader("2. Distribución de la Muestra")
            st.write("Volumen de eventos analizados por cohorte")
            
            fig2, ax2 = plt.subplots(figsize=(6, 5))
            df_cohort = df_vis[df_vis['education'].isin(['High school degree', 'University degree'])]
            sns.countplot(data=df_cohort, x='education', ax=ax2, palette="Pastel1")
            ax2.set_title("Volumen de Interacciones por Nivel Educativo")
            ax2.set_ylabel("Número de Eventos")
            ax2.set_xlabel("Cohorte")
            st.pyplot(fig2)
            
        st.divider()
        
        st.subheader("3. Top 10 Actividades Más Frecuentes")
        st.write("Visión general del comportamiento en la plataforma (Global)")
        
        fig3, ax3 = plt.subplots(figsize=(10, 5))
        top_acts = df_vis['Activity'].value_counts().nlargest(10).reset_index()
        top_acts.columns = ['Activity', 'Count']
        
        sns.barplot(data=top_acts, y='Activity', x='Count', ax=ax3, palette="viridis")
        ax3.set_title("Top 10 Actividades en MIT App Inventor")
        ax3.set_xlabel("Frecuencia Absoluta (Eventos)")
        ax3.set_ylabel("Actividad [Tipo de Elemento] Acción")
        
        st.pyplot(fig3)
        st.divider()
        st.subheader("4. Distribución del Esfuerzo (Designer vs Blocks)")
        st.write("Proporción del volumen de interacciones según el entorno")
        
        # 1. Reducimos el tamaño de (6,6) a (4,4) para que sea más compacto y académico
        fig4, ax4 = plt.subplots(figsize=(4, 4)) 
        
        # Filtramos y normalizamos los espacios de trabajo
        df_pie = df_vis[df_vis['Workspace'].str.contains('Designer|Block', case=False, na=False)].copy()
        df_pie['Workspace_Norm'] = df_pie['Workspace'].apply(lambda x: 'Designer' if 'designer' in str(x).lower() else 'Blocks')
        
        # Contamos cuántos eventos hay en cada uno
        workspace_counts = df_pie['Workspace_Norm'].value_counts()
        
        # Paleta de colores coherente con el Boxplot
        colores_pastel = sns.color_palette("Set2")[0:2]
        
        # Generar el gráfico de pastel
        # 2. Cambiamos autopct='%1.2f%%' para mostrar EXACTAMENTE 2 decimales (ej. 78.15%)
        ax4.pie(workspace_counts, labels=workspace_counts.index, autopct='%1.2f%%', 
                startangle=90, colors=colores_pastel, 
                wedgeprops={'edgecolor': 'white', 'linewidth': 1.5},
                textprops={'fontsize': 10}) # Reducimos un poco la fuente para que encaje bien
        
        ax4.set_title("Proporción de Eventos", fontsize=12)
        
        # 3. Evitamos que Streamlit estire el gráfico a todo el ancho de la pantalla
        st.pyplot(fig4, use_container_width=False)
