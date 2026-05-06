import shutil
import string
import secrets
import subprocess
from pathlib import Path
from functools import wraps

from flask import Blueprint, render_template, request, redirect, flash, session, url_for, Response
from flask import jsonify
from flask import make_response
from app.auth import login_with_email_password
from app.core.instance_manager import (
    crear_instancia_desde_dashboard
)
from firebase_admin import firestore
from app.core.logs import logs_bp
import requests
from firebase_admin import auth

db = firestore.client()
bp = Blueprint('routes', __name__)
bp.register_blueprint(logs_bp)

def nocache(view):
    @wraps(view)
    def no_cache_view(*args, **kwargs):
        response = make_response(view(*args, **kwargs))
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, post-check=0, pre-check=0, max-age=0'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '-1'
        return response
    return no_cache_view


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        user_data = login_with_email_password(email, password)

        if user_data:
            session['user'] = user_data['localId']
            flash(f"Welcome, {email}")
            return redirect('/dashboard')
        else:
            flash("Incorrect email or password")

    return render_template('login.html')

@bp.route('/')
def index():
    return redirect(url_for('routes.login'))  


@bp.route('/dashboard')
@nocache
def dashboard():

    if 'user' not in session:
        return redirect('/login')
    return render_template('dashboard.html')


@bp.route('/instances/new', methods=['POST'])
def create_instance():
    store_name = (request.form.get('store_name') or "").strip()
    manager_name = (request.form.get('manager_name') or "").strip()
    gender = (request.form.get('gender') or "").strip()
    email = (request.form.get('email') or "").strip()

    if not store_name or not manager_name or not gender or not email:
        return jsonify({"status": "error", "message": "Todos los campos son requeridos."}), 400

    result = crear_instancia_desde_dashboard(store_name, manager_name, gender, email)
    if result["ok"]:
        return jsonify({"status": "success", "message": result["message"]})
    return jsonify({"status": "error", "message": result["message"]}), 500


@bp.route('/instances')
@nocache
def view_instances():
    if 'user' not in session:
        return redirect(url_for('routes.login'))  
    
    docs = db.collection("instancias").stream()
    instances = [doc.to_dict() for doc in docs]
    return render_template('instances.html', instances=instances)


@bp.route("/crear-instancia")
@nocache
def crear_instancia():
    return redirect(url_for('routes.view_instances'))

@bp.route('/instances/stop/<name>', methods=['POST'])
def stop_instance(name):
    try:
        subprocess.run(['docker', 'stop', name], check=True)
        docs = list(db.collection("instancias").where("instance_name", "==", name).limit(1).stream())
        if docs:
            docs[0].reference.update({
                "status": "Detenida"
            })
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@bp.route('/instances/credentials/<instance_name>')
def instance_credentials(instance_name):
    docs = list(db.collection("instancias").where("instance_name", "==", instance_name).limit(1).stream())
    if not docs:
        return jsonify({"success": False, "message": "Instancia no encontrada"}), 404

    data = docs[0].to_dict() or {}
    return jsonify({
        "success": True,
        "store_name": data.get("store_name"),
        "local_url": data.get("local_url"),
        "wp_admin_url": data.get("wp_admin_url"),
        "wp_admin_user": data.get("wp_admin_user"),
        "wp_admin_password": data.get("wp_admin_password"),
        "database_name": data.get("database_name"),
        "database_user": data.get("database_user"),
        "database_password": data.get("database_password")
    })


@bp.route('/instances/errors/<instance_name>')
def instance_errors(instance_name):
    docs = list(db.collection("instancias").where("instance_name", "==", instance_name).limit(1).stream())
    if not docs:
        return jsonify({"success": False, "message": "Instancia no encontrada"}), 404
    data = docs[0].to_dict() or {}
    return jsonify({
        "success": True,
        "status": data.get("status"),
        "installation_step": data.get("installation_step"),
        "installation_progress": data.get("installation_progress"),
        "last_error": data.get("last_error", ""),
        "plugin_warnings": data.get("plugin_warnings", []),
        "installation_logs": data.get("installation_logs", []),
    })


def _docker_compose_command():
    probe = subprocess.run(["docker", "compose", "version"], capture_output=True, text=True)
    if probe.returncode == 0:
        return ["docker", "compose"]
    return ["docker-compose"]


@bp.route('/instances/delete/<name>', methods=['POST'])
def delete_instance(name):
    try:
        docs = list(db.collection("instancias").where("instance_name", "==", name).limit(1).stream())
        if not docs:
            flash(f"No se encontró la tienda '{name}' en Firestore.")
            return redirect("/instances")

        doc_snapshot = docs[0]
        instancia = doc_snapshot.to_dict() or {}
        instance_dir = Path(__file__).resolve().parents[1] / "local_instances" / name
        compose_path = instance_dir / "docker-compose.yml"

        if compose_path.exists():
            down_cmd = _docker_compose_command() + ["-f", str(compose_path), "down", "-v", "--remove-orphans"]
            subprocess.run(down_cmd, cwd=str(instance_dir), check=False, capture_output=True, text=True)

        container_name = instancia.get("wordpress_container") or instancia.get("instance_name", name)
        db_container = instancia.get("database_container") or f"{container_name}_db"
        subprocess.run(["docker", "rm", "-f", container_name], check=False, capture_output=True, text=True)
        subprocess.run(["docker", "rm", "-f", db_container], check=False, capture_output=True, text=True)

        if instance_dir.exists():
            shutil.rmtree(instance_dir, ignore_errors=True)

        doc_snapshot.reference.delete()
        flash("Tienda eliminada correctamente.")
    except Exception as e:
        flash(f"Ocurrió un error al eliminar la tienda: {str(e)}")

    return redirect("/instances")


@bp.route('/instances/logs/<instance_name>')
@nocache
def instance_logs(instance_name):
    if 'user' not in session:
        return redirect(url_for('routes.login'))  
    
    return render_template('instance_logs.html', instance_name=instance_name)


@bp.route('/instances/json')
def view_instances_json():
    docs = db.collection("instancias").stream()
    instances = []
    for doc in docs:
        data = doc.to_dict() or {}
        if data.get("type") != "woocommerce":
            continue
        instances.append(data)
    instances.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return jsonify({"instances": instances})


@bp.route('/api/system-stats')
def obtener_datos_remotos():
    try:
        res = requests.get('http://5.161.80.186:5002/api/system-stats', timeout=2)
        data = res.json()
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

#MODULO DE USUARIOS

@bp.route('/usuarios')
@nocache
def pagina_usuarios():
    if 'user' not in session:
        return redirect(url_for('routes.login'))  
    return render_template('users.html')


@bp.route('/api/users', methods=['GET'])
def obtener_usuarios():
    try:
        usuarios = []
        docs = db.collection('usuarios').stream()
        for doc in docs:
            data = doc.to_dict()
            data['id'] = doc.id
            usuarios.append(data)
        current_uid = session.get("user")
        return jsonify({"usuarios": usuarios, "current_uid": current_uid})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

def generar_contrasena_aleatoria(longitud=10):
    caracteres = string.ascii_letters + string.digits
    return ''.join(secrets.choice(caracteres) for _ in range(longitud))

@bp.route('/api/users', methods=['POST'])
def crear_usuario():
    try:
        data = request.json
        password = data.get("password") or generar_contrasena_aleatoria()

        user_record = auth.create_user(
            email=data["email"],
            password=password,
        )

        nuevo = {
            "name": data.get("name"),
            "email": data.get("email"),
            "status": "active",
            
        }

        db.collection('usuarios').document(user_record.uid).set(nuevo)

        return jsonify({"message": "Usuario creado correctamente", "password": password}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@bp.route('/api/users/<id>', methods=['PUT'])
def actualizar_usuario(id):
    try:
        data = request.json

        db.collection('usuarios').document(id).update({
            "name": data.get("name"),
            "email": data.get("email"),
            "status": data.get("status"),
        })
        updates = {}

        if data.get("email"):
            updates["email"] = data["email"]

        if data.get("name"):
            updates["display_name"] = data["name"]

        if data.get("password"):
            updates["password"] = data["password"]

        auth.update_user(uid=id, **updates)

        return jsonify({"message": "Usuario actualizado correctamente"})
    
    except Exception as e:
        print("Error al actualizar usuario:", e)
        return jsonify({"error": str(e)}), 500



   
    

@bp.route('/api/users/<id>', methods=['DELETE'])
def eliminar_usuario(id):
    try:
        auth.delete_user(id)
        db.collection('usuarios').document(id).delete()

        return jsonify({"message": "Usuario eliminado correctamente"})
    except auth.AuthError as e:
        return jsonify({"error": f"Error en Auth: {str(e)}"}), 500
    except Exception as e:
        return jsonify({"error": f"Error general: {str(e)}"}), 500

#modulo de servidores


@bp.route('/servers')
def servers_page():
    if 'user' not in session:
        return redirect(url_for('routes.login'))
    return render_template('servers.html')


@bp.route('/api/servers', methods=['GET'])
def get_servers():
    try:
        docs = db.collection("servidores").stream()
        servers = []
        for doc in docs:
            s = doc.to_dict() or {}
            s["id"] = doc.id

            has_any = False
            for _ in db.collection("instancias").where("server_id", "==", doc.id).limit(1).stream():
                has_any = True
                break
            s["instances_count"] = 1 if has_any else 0

            servers.append(s)
        return jsonify({"servers": servers})
    except Exception as e:
        return jsonify({"error": str(e)}), 500



@bp.route('/api/servers', methods=['POST'])
def add_server():
    try:
        data = request.form.to_dict()
        data["activo"] = True
        data["puerto_base"] = int(data.get("puerto_base", 8000))

        new_ref = db.collection("servidores").document()
        new_ref.set({
            "name": data["name"],
            "ip": data["ip"],
            "username": data["username"],
            "password": data["password"],
            "puerto_base": data["puerto_base"],
            "activo": True
        })
        msg = (
            "Servidor creado. ⚠️ Verifica la configuración antes de usarlo: "
            "1) Acceso SSH OK, 2) Docker y docker-compose instalados, "
            "3) Puertos 80/443 abiertos en firewall, 4) DNS apuntado si aplica."
        )
        return jsonify({"success": True, "message": msg})
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500



@bp.route('/api/servers/delete/<id>', methods=['POST'])
def delete_server(id):
    try:
        has_any = False
        for _ in db.collection("instancias").where("server_id", "==", id).limit(1).stream():
            has_any = True
            break

        if has_any:
            if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
                return jsonify({
                    "success": False,
                    "reason": "HAS_INSTANCES",
                    "message": "No puedes eliminar este servidor porque tiene instancias asociadas."
                }), 409
            flash("No puedes eliminar este servidor porque tiene instancias asociadas.")
            return redirect("/servers")

        db.collection("servidores").document(id).delete()

        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
            return jsonify({"success": True, "message": "Servidor eliminado."})
        flash("Servidor eliminado.")
        return redirect("/servers")

    except Exception as e:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest" or request.is_json:
            return jsonify({"success": False, "message": str(e)}), 500
        flash(f"Error al eliminar: {e}")
        return redirect("/servers")



@bp.route('/api/next-server', methods=['GET'])
def obtener_proximo_servidor():
    return jsonify({"error": "La creación local ya no requiere servidor remoto."}), 400

    

#cerrar sesion
@bp.route('/logout')
def logout():
    session.clear()  
    return redirect(url_for("routes.login"))
