import os
from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from bson.objectid import ObjectId
from database import conexion_db

app = Flask(__name__)
app.secret_key = 'clave_secreta_utelve'

# Conexión a MongoDB Atlas
db = conexion_db()
libros_col = db['libros']
usuarios_col = db['usuarios']

# Configuración de subidas
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
app.config['UPLOAD_PORTADAS'] = os.path.join(BASE_DIR, 'static/img/portadas')
app.config['UPLOAD_PDFS'] = os.path.join(BASE_DIR, 'static/uploads/pdfs')

os.makedirs(app.config['UPLOAD_PORTADAS'], exist_ok=True)
os.makedirs(app.config['UPLOAD_PDFS'], exist_ok=True)

# --- RUTAS ---

@app.route('/')
def index():
    todos = list(libros_col.find())
    return render_template('index.html', libros=todos)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = usuarios_col.find_one({"email": email})
        
        if user and check_password_hash(user['password'], password):
            session['usuario'] = user['nombre'] 
            session['user_id'] = str(user['_id'])
            return redirect(url_for('dashboard'))
        
        return "Correo o contraseña incorrectos"
    return render_template('login.html')

@app.route('/registrarse', methods=['GET', 'POST'])
def registrarse():
    if request.method == 'POST':
        nombre = request.form.get('nombre_usuario')
        email = request.form.get('email')
        password = request.form.get('password')
        hashed_pw = generate_password_hash(password)
        usuarios_col.insert_one({"nombre": nombre, "email": email, "password": hashed_pw})
        return redirect(url_for('login'))
    return render_template('registrarse.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# --- PANEL DE CONTROL ---

@app.route('/dashboard')
def dashboard():
    uid = session.get('user_id')
    query = request.args.get('q', '') # Captura lo que el usuario escribe

    # Filtro base: si hay búsqueda, buscamos en título o autor
    filtro_busqueda = {}
    if query:
        filtro_busqueda = {
            "$or": [
                {"titulo": {"$regex": query, "$options": "i"}},
                {"autor": {"$regex": query, "$options": "i"}}
            ]
        }

    # 1. Mis Libros (Siempre filtrados por el usuario actual + búsqueda si existe)
    filtro_mis_libros = {"usuarios_con_acceso": uid}
    if query:
        filtro_mis_libros.update(filtro_busqueda)
    mis_libros = list(libros_col.find(filtro_mis_libros))
    mis_libros_ids = [str(l['_id']) for l in mis_libros]

    # 2. Categorías (Combinamos el filtro de categoría con el de búsqueda)
    def buscar_por_categoria(cat_name):
        f = {"categoria": {"$regex": cat_name, "$options": "i"}}
        if query:
            f.update(filtro_busqueda)
        return list(libros_col.find(f))

    novelas = buscar_por_categoria("novela")
    comics = buscar_por_categoria("comic")
    mangas = buscar_por_categoria("manga")

    # 3. Libros Generales (Excluyendo las otras categorías + búsqueda)
    filtro_generales = {"categoria": {"$nin": ["Novela", "Cómic", "Manga", "novela", "comic", "manga"]}}
    if query:
        filtro_generales.update(filtro_busqueda)
    generales = list(libros_col.find(filtro_generales))

    return render_template('dashboard.html', 
                           mis_libros=mis_libros, 
                           mis_libros_ids=mis_libros_ids,
                           novelas=novelas, 
                           comics=comics, 
                           mangas=mangas, 
                           generales=generales)

@app.route('/nuevo-libro')
def formulario_registro():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    return render_template('registro_libro.html')

@app.route('/guardar-libro', methods=['POST'])
def guardar_libro():
    if 'user_id' not in session: 
        return redirect(url_for('login'))
    
    try:
        nuevo_libro = {
            "titulo": request.form.get('titulo'),
            "autor": request.form.get('autor'),
            "formato": request.form.get('formato'),
            "categoria": request.form.get('categoria'),
            "precio": request.form.get('precio'),
            "tipo_acceso": request.form.get('tipo_acceso'),
            "portada": "default.jpg",
            "pdf": "",
            # CLAVE: Guardamos el ID del usuario que crea el libro
            "creador_id": session['user_id'] 
        }

        f_portada = request.files.get('portada')
        if f_portada and f_portada.filename != '':
            nombre_portada = secure_filename(f_portada.filename)
            f_portada.save(os.path.join(app.config['UPLOAD_PORTADAS'], nombre_portada))
            nuevo_libro["portada"] = nombre_portada

        f_pdf = request.files.get('archivo_pdf')
        if f_pdf and f_pdf.filename != '':
            nombre_pdf = secure_filename(f_pdf.filename)
            f_pdf.save(os.path.join(app.config['UPLOAD_PDFS'], nombre_pdf))
            nuevo_libro["pdf"] = nombre_pdf

        libros_col.insert_one(nuevo_libro)
        return redirect(url_for('dashboard'))

    except Exception as e:
        return f"Error al guardar: {e}"

@app.route('/eliminar/<id>')
def eliminar(id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    try:
        # PROTECCIÓN: Solo borra si el ID del libro Y el creador_id coinciden
        resultado = libros_col.delete_one({
            '_id': ObjectId(id),
            'creador_id': session['user_id']
        })
        
        if resultado.deleted_count == 0:
            return "No tienes permiso para borrar este libro o no te pertenece."

        return redirect(url_for('dashboard'))
    except Exception as e:
        return f"Error al eliminar: {e}"
    # En app.py
@app.route('/comprar/<libro_id>')
def comprar_libro(libro_id):
    uid = session['user_id']
    # Esto guarda el ID del usuario dentro del libro en MongoDB
    libros_col.update_one(
        {"_id": ObjectId(libro_id)},
        {"$addToSet": {"usuarios_con_acceso": uid}}
    )
    flash("¡Libro añadido!")
    return redirect(url_for('dashboard'))

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)