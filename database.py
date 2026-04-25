import os
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv()

def conexion_db():
    try:
        # Esto jala la URL de tu archivo .env
        uri = os.getenv("MONGO_URI")
        client = MongoClient(uri)
        # Asegúrate de que el nombre de la DB sea el correcto
        db = client['TintaNube_DB'] 
        print("¡Conexión exitosa a MongoDB Atlas!")
        return db
    except Exception as e:
        print(f"Error de conexión: {e}")
        return None