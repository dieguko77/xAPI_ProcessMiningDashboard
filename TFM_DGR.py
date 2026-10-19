import pandas as pd
from sqlalchemy import create_engine

# Tu conexión exacta a Neon
DATABASE_URI = 'postgresql://neondb_owner:npg_Ovsjdyw9xr3e@ep-silent-meadow-anssrw12.c-6.us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require'

try:
    # 1. Crear el motor de conexión
    engine = create_engine(DATABASE_URI)
    
    # 2. Comprobar la conexión y mostrar mensaje de éxito
    query_version = "SELECT version();" 
    df_version = pd.read_sql(query_version, engine)
    
    print("¡Conexión exitosa! 🎉")
    print("Estás conectado a:", df_version.iloc[0,0])
    print("-" * 50)
    
    # 3. Obtener la lista de tablas disponibles
    query_tablas = """
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = 'public'
    """
    df_tablas = pd.read_sql(query_tablas, engine)
    
    print("\nLas tablas en tu base de datos son:")
    print(df_tablas)
    print("-" * 50)
    
    # 4. Ver los datos (IMPORTANTE: Cambia 'nombre_de_la_tabla' por el nombre real que te aparezca arriba)
    nombre_tabla = 'action' 
    
    # Este condicional evita que el código dé error si aún no has puesto el nombre real
    if nombre_tabla == 'action':
        query_datos = f"SELECT * FROM {nombre_tabla} LIMIT 5;"
        df_datos = pd.read_sql(query_datos, engine)
        
        print(f"\nPrimeras 5 filas de la tabla '{nombre_tabla}':")
        print(df_datos.head())
        print("\nColumnas disponibles:")
        print(df_datos.columns.tolist())
    else:
        print("\n(⚠️ Recuerda cambiar la variable 'nombre_tabla' en el código por el nombre real de tu tabla para ver los datos)")

except Exception as e:
    print("Hubo un problema durante la ejecución:")
    print(e)