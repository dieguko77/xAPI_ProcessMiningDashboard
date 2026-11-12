# EPM Engine: Motor Universal de Minería de Procesos (xAPI)

Aplicación analítica integral desarrollada como Trabajo Fin de Máster para la Universidad de Cádiz (UCA). Este motor permite la ingesta, estandarización y análisis de registros de eventos (Event Logs) utilizando técnicas de Process Mining, proporcionando un entorno gráfico unificado para el descubrimiento de grafos, análisis estadístico de cuellos de botella y visualización interactiva.

## Características Principales

- **Ingesta Universal:** Soporte para archivos locales (.csv, .json) y conexión directa a bases de datos relacionales (PostgreSQL/NeonDB) mediante SQLAlchemy.
- **Wizard Dinámico:** Mapeo interactivo de variables estandarizadas (Case ID, Activity, Timestamp) y variables de agrupación genéricas.
- **Descubrimiento DFG (Módulo 2):** Generación algorítmica de grafos *Directly-Follows* con ajuste dinámico de umbrales de frecuencia y rendimiento usando PM4Py.
- **Estadística y Rendimiento (Módulo 3):** Cálculo de *Sojourn Times*, validación de supuestos de normalidad (Shapiro-Wilk) y contraste de hipótesis autónomo (Mann-Whitney U / T-Student) mediante SciPy.
- **Visualización Analítica (Módulo 4):** Paneles dinámicos renderizados con Seaborn y Matplotlib con exportación directa y ajuste automático de unidades temporales.

## Stack Tecnológico
- **Frontend & Core:** Python 3.15, Streamlit
- **Process Mining:** PM4Py, Graphviz
- **Análisis de Datos:** Pandas, SciPy, Matplotlib, Seaborn
- **Base de Datos:** SQLAlchemy, psycopg2 (PostgreSQL)
- **Infraestructura:** Docker, Docker Compose

## Instalación y Despliegue (Docker)

La aplicación está completamente contenerizada. Para ejecutarla en cualquier máquina sin necesidad de instalar dependencias locales, sigue estos pasos:

1. Clona este repositorio:
   ```bash
   git clone [https://github.com/dieguko77/xAPI_ProcessMiningDashboard.git](https://github.com/dieguko77/xAPI_ProcessMiningDashboard.git)
   cd xAPI_ProcessMiningDashboard