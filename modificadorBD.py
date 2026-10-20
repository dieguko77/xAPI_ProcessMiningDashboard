import numpy as np
import pandas as pd

# 1. Cargar el CSV original
df = pd.read_csv("backup_temporal_xapi.csv")

# 2. Configurar semilla aleatoria para reproducibilidad
np.random.seed(42)

# 3. Obtener casos únicos (agrupados por usuario y proyecto)
cases = (
    df[["original_actor_id", "project_raw"]]
    .drop_duplicates()
    .reset_index(drop=True)
)

# 4. Generar fechas de inicio aleatorias para cada proceso
start_dates = pd.date_range(start="2023-01-15", end="2023-11-30", freq="h")
cases["case_start"] = np.random.choice(start_dates, size=len(cases))

# 5. Unir información de casos al dataframe
df_modified = df.merge(cases, on=["original_actor_id", "project_raw"])

# 6. Recalcular marcas de tiempo con lapsos realistas
new_timestamps = []
for (actor, proj), group in df_modified.groupby(
    ["original_actor_id", "project_raw"], sort=False
):
  case_start = group["case_start"].iloc[0]
  n_events = len(group)

  time_deltas = np.random.exponential(scale=180, size=n_events)  # media 3 min
  time_deltas = np.clip(time_deltas, 2, 3600)  # entre 2 seg y 1 hora
  time_deltas[0] = 0

  cumulative_deltas = pd.to_timedelta(np.cumsum(time_deltas), unit="s")
  adjusted_dt = case_start + cumulative_deltas
  new_timestamps.extend(adjusted_dt)

# 7. Asignar timestamps en el formato exacto original
df_modified["dt_new"] = new_timestamps
df_modified["timestamp"] = df_modified["dt_new"].dt.strftime(
    "%Y-%m-%d %H:%M:%S+00:00"
)

# 8. Guardar resultado final
df_final = df_modified[df.columns]
df_final.to_csv("backup_temporal_xapi_process_mining.csv", index=False)
print("¡Archivo generado con éxito!")