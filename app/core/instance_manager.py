import re
import secrets
import socket
import string
import subprocess
import unicodedata
from datetime import datetime
from pathlib import Path

from firebase_admin import firestore


BASE_PORT = 8081
PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOCAL_INSTANCES_DIR = PROJECT_ROOT / "local_instances"
DB_ROOT_PASSWORD = "root_local_woocommerce"


def get_db():
    return firestore.client()


def _sanitize_slug(value):
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    return slug or "tienda"


def _random_password(length=16):
    chars = string.ascii_letters + string.digits
    return "".join(secrets.choice(chars) for _ in range(length))


def _next_sequence():
    db = get_db()
    docs = db.collection("instancias").stream()
    max_seq = 0
    for doc in docs:
        data = doc.to_dict() or {}
        instance_name = data.get("instance_name", "")
        match = re.search(r"_(\d{4})$", instance_name)
        if match:
            max_seq = max(max_seq, int(match.group(1)))
    return max_seq + 1


def _next_port():
    db = get_db()
    used_ports = set()
    for doc in db.collection("instancias").where("environment", "==", "local").stream():
        data = doc.to_dict() or {}
        port = data.get("local_port")
        if isinstance(port, int):
            used_ports.add(port)

    port = BASE_PORT
    while port in used_ports or not _is_port_free(port):
        port += 1
    return port


def _is_port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def _docker_compose_command():
    probe = subprocess.run(
        ["docker", "compose", "version"],
        capture_output=True,
        text=True
    )
    if probe.returncode == 0:
        return ["docker", "compose"]
    return ["docker-compose"]


def _build_compose_content(instance_name, db_name, db_user, db_password, local_port):
    return f"""services:
  db:
    image: mariadb:11
    container_name: {instance_name}_db
    restart: unless-stopped
    environment:
      MARIADB_ROOT_PASSWORD: {DB_ROOT_PASSWORD}
      MARIADB_DATABASE: {db_name}
      MARIADB_USER: {db_user}
      MARIADB_PASSWORD: {db_password}
    volumes:
      - ./db_data:/var/lib/mysql

  wordpress:
    image: wordpress:php8.2-apache
    container_name: {instance_name}
    restart: unless-stopped
    depends_on:
      - db
    ports:
      - "{local_port}:80"
    environment:
      WORDPRESS_DB_HOST: db:3306
      WORDPRESS_DB_NAME: {db_name}
      WORDPRESS_DB_USER: {db_user}
      WORDPRESS_DB_PASSWORD: {db_password}
    volumes:
      - ./wp_data:/var/www/html
"""


def _write_compose_file(instance_name, compose_content):
    instance_dir = LOCAL_INSTANCES_DIR / instance_name
    instance_dir.mkdir(parents=True, exist_ok=True)
    compose_path = instance_dir / "docker-compose.yml"
    compose_path.write_text(compose_content, encoding="utf-8")
    return compose_path, instance_dir


def _save_initial_instance(payload):
    db = get_db()
    instance_ref = db.collection("instancias").document(payload["instance_name"])
    instance_ref.set(payload)
    return instance_ref


def crear_instancia_desde_dashboard(store_name, manager_name, gender, email):
    sequence = _next_sequence()
    suffix = f"{sequence:04d}"
    slug = _sanitize_slug(store_name)
    slug_safe = slug.replace("-", "_")
    instance_name = f"woo_{slug_safe}_{suffix}"
    database_name = f"woo_db_{suffix}"
    database_user = f"woo_user_{suffix}"
    database_password = _random_password()
    wp_admin_user = f"admin_{suffix}"
    wp_admin_password = _random_password()
    local_port = _next_port()
    local_url = f"http://localhost:{local_port}"
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    payload = {
        "store_name": store_name,
        "manager_name": manager_name,
        "gender": gender,
        "email": email,
        "slug": slug,
        "instance_name": instance_name,
        "database_name": database_name,
        "database_user": database_user,
        "database_password": database_password,
        "wp_admin_user": wp_admin_user,
        "wp_admin_password": wp_admin_password,
        "local_port": local_port,
        "local_url": local_url,
        "status": "Configurando",
        "type": "woocommerce",
        "environment": "local",
        "created_at": created_at
    }

    instance_ref = _save_initial_instance(payload)

    try:
        compose_content = _build_compose_content(
            instance_name=instance_name,
            db_name=database_name,
            db_user=database_user,
            db_password=database_password,
            local_port=local_port
        )
        compose_path, instance_dir = _write_compose_file(instance_name, compose_content)
        compose_cmd = _docker_compose_command()
        up_cmd = compose_cmd + ["-f", str(compose_path), "up", "-d"]
        run_result = subprocess.run(
            up_cmd,
            cwd=str(instance_dir),
            capture_output=True,
            text=True
        )
        if run_result.returncode != 0:
            raise RuntimeError(run_result.stderr.strip() or run_result.stdout.strip() or "Error desconocido de Docker.")

        instance_ref.update({
            "status": "Activa",
            "woocommerce_status": "pendiente_de_instalacion"
        })
        return {
            "ok": True,
            "message": f"Tienda creada correctamente en {local_url}",
            "instance_name": instance_name
        }
    except Exception as exc:
        instance_ref.update({
            "status": "Error",
            "error_message": f"No se pudo levantar Docker local: {str(exc)}"
        })
        return {
            "ok": False,
            "message": f"No se pudo levantar Docker local: {str(exc)}"
        }

