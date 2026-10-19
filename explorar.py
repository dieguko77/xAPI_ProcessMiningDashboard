import pandas as pd
from sqlalchemy import create_engine

URI = (
    "postgresql://neondb_owner:npg_Ovsjdyw9xr3e@"
    "ep-silent-meadow-anssrw12.c-6.us-east-1.aws.neon.tech/"
    "neondb?sslmode=require"
)
engine = create_engine(URI)

print("🔗 BUSCANDO LOS ESLABONES DE CONEXIÓN...\n")

print("1. Columnas de ELEMENT:", pd.read_sql("SELECT column_name FROM information_schema.columns WHERE table_name='element'", engine)['column_name'].tolist())
print("2. Columnas de SCREEN:", pd.read_sql("SELECT column_name FROM information_schema.columns WHERE table_name='screen'", engine)['column_name'].tolist())
print("3. Columnas de PROJECT:", pd.read_sql("SELECT column_name FROM information_schema.columns WHERE table_name='project'", engine)['column_name'].tolist())

print("\n📋 LISTADO DE PROYECTOS EXISTENTES:")
df_proyectos = pd.read_sql("SELECT * FROM project LIMIT 10", engine)
print(df_proyectos)