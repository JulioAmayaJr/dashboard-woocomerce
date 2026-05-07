import re
import secrets
import socket
import string
import subprocess
import threading
import time
import traceback
import unicodedata
from datetime import datetime
from pathlib import Path

from firebase_admin import firestore


BASE_PORT = 8081
PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOCAL_INSTANCES_DIR = PROJECT_ROOT / "local_instances"
DB_ROOT_PASSWORD = "root_local_woocommerce"
WAIT_TIMEOUT_SECONDS = 300

REQUIRED_PLUGINS = [
    {
        "name": "woocommerce",
        "slug": "woocommerce",
    },
    {
        "name": "Starter Templates",
        "slug": "astra-sites",
    },
]

OPTIONAL_PLUGIN_SLUGS = [
    "elementor",
    "woocommerce-paypal-payments",
    "woo-cart-abandonment-recovery",
    "checkout-field-editor",
    "woocommerce-payments",
]


def get_db():
    return firestore.client()


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _sanitize_slug(value):
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    return slug or "tienda"


def _random_password(length=16):
    chars = string.ascii_letters + string.digits
    return "".join(secrets.choice(chars) for _ in range(length))


def _get_instance(instance_name):
    doc = get_db().collection("instancias").document(instance_name).get()
    return doc.to_dict() if doc.exists else None


def _update_instance(instance_name, **kwargs):
    kwargs["updated_at"] = _now()
    get_db().collection("instancias").document(instance_name).update(kwargs)


def _append_log(instance_name, message):
    data = _get_instance(instance_name) or {}
    logs = list(data.get("installation_logs", []))
    logs.append(f"{_now()} - {message}")
    _update_instance(instance_name, installation_logs=logs)


def _next_sequence():
    max_seq = 0
    for doc in get_db().collection("instancias").stream():
        data = doc.to_dict() or {}
        match = re.search(r"_(\d{4})$", data.get("instance_name", ""))
        if match:
            max_seq = max(max_seq, int(match.group(1)))
    return max_seq + 1


def _is_port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def _next_port():
    used_ports = set()

    for doc in get_db().collection("instancias").where("environment", "==", "local").stream():
        port = (doc.to_dict() or {}).get("local_port")
        if isinstance(port, int):
            used_ports.add(port)

    port = BASE_PORT
    while port in used_ports or not _is_port_free(port):
        port += 1

    return port


def _docker_compose_command():
    result = subprocess.run(["docker", "compose", "version"], capture_output=True, text=True)
    return ["docker", "compose"] if result.returncode == 0 else ["docker-compose"]


def _run_command(command, cwd=None, timeout=180):
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)

    if result.returncode != 0:
        raise RuntimeError(
            f"Comando falló: {' '.join(command)}\n"
            f"stdout: {(result.stdout or '').strip()}\n"
            f"stderr: {(result.stderr or '').strip()}"
        )

    return (result.stdout or "").strip()


def _run_command_raw(command, cwd=None, timeout=180):
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return {
        "code": result.returncode,
        "stdout": (result.stdout or "").strip(),
        "stderr": (result.stderr or "").strip(),
    }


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


def _wait_mariadb(instance_name):
    db_container = f"{instance_name}_db"
    start = time.time()
    last_error = ""

    while time.time() - start < WAIT_TIMEOUT_SECONDS:
        try:
            _run_command(
                [
                    "docker",
                    "exec",
                    db_container,
                    "mariadb-admin",
                    "ping",
                    "-h",
                    "127.0.0.1",
                    "-uroot",
                    f"-p{DB_ROOT_PASSWORD}",
                ],
                timeout=30,
            )
            return
        except Exception as exc:
            last_error = str(exc)
            time.sleep(3)

    raise RuntimeError(f"MariaDB no estuvo lista a tiempo. {last_error}")


def _wait_wordpress_files(instance_name):
    checks = [
        ["docker", "exec", instance_name, "test", "-f", "/var/www/html/wp-includes/version.php"],
        ["docker", "exec", instance_name, "test", "-d", "/var/www/html/wp-admin"],
        ["docker", "exec", instance_name, "test", "-f", "/var/www/html/wp-config-docker.php"],
    ]

    start = time.time()
    last_error = ""

    while time.time() - start < WAIT_TIMEOUT_SECONDS:
        ready = True

        for command in checks:
            result = _run_command_raw(command, timeout=20)
            if result["code"] != 0:
                ready = False
                last_error = result["stderr"] or result["stdout"]
                break

        if ready:
            return

        time.sleep(3)

    raise RuntimeError(f"WordPress no terminó de copiar archivos. {last_error}")


def _wait_wp_config(instance_name):
    start = time.time()
    last_error = ""

    while time.time() - start < WAIT_TIMEOUT_SECONDS:
        result = _run_command_raw(
            ["docker", "exec", instance_name, "test", "-f", "/var/www/html/wp-config.php"],
            timeout=20,
        )

        if result["code"] == 0:
            return

        last_error = result["stderr"] or result["stdout"]
        time.sleep(3)

    raise RuntimeError(f"No se detectó wp-config.php a tiempo. {last_error}")


def _wp_cli_command(instance_name, args):
    data = _get_instance(instance_name) or {}
    network = f"{instance_name}_default"

    return [
        "docker",
        "run",
        "--rm",
        "--volumes-from",
        instance_name,
        "--network",
        network,
        "-e",
        "WORDPRESS_DB_HOST=db:3306",
        "-e",
        f"WORDPRESS_DB_NAME={data.get('database_name')}",
        "-e",
        f"WORDPRESS_DB_USER={data.get('database_user')}",
        "-e",
        f"WORDPRESS_DB_PASSWORD={data.get('database_password')}",
        "wordpress:cli",
        "--allow-root",
        "--path=/var/www/html",
        *args,
    ]


def _log_result(instance_name, label, command, result):
    _append_log(instance_name, f"{label} | cmd: {' '.join(command)}")
    _append_log(instance_name, f"{label} | exit_code: {result['code']}")
    _append_log(instance_name, f"{label} | stdout: {result['stdout'] or '-'}")
    _append_log(instance_name, f"{label} | stderr: {result['stderr'] or '-'}")


def _run_wp_cli(instance_name, args, label, timeout=180, fail_hard=True):
    command = _wp_cli_command(instance_name, args)

    _append_log(instance_name, f"{label} | ejecutando")

    result = _run_command_raw(command, timeout=timeout)
    _log_result(instance_name, label, command, result)

    if result["code"] != 0 and fail_hard:
        raise RuntimeError(
            f"{label} falló.\n"
            f"stdout: {result['stdout']}\n"
            f"stderr: {result['stderr']}"
        )

    return result


def _run_wp_cli_retry(instance_name, args, label, attempts=2, sleep_seconds=3, timeout=180, fail_hard=True):
    last_result = None

    for attempt in range(1, attempts + 1):
        _append_log(instance_name, f"{label} | intento {attempt}/{attempts}")
        last_result = _run_wp_cli(instance_name, args, label, timeout=timeout, fail_hard=False)

        if last_result["code"] == 0:
            return last_result

        time.sleep(sleep_seconds)

    if fail_hard:
        raise RuntimeError(
            f"{label} falló después de {attempts} intentos.\n"
            f"stdout: {(last_result or {}).get('stdout', '')}\n"
            f"stderr: {(last_result or {}).get('stderr', '')}"
        )

    return last_result


def _fix_wordpress_permissions(instance_name):
    _append_log(instance_name, "Corrigiendo permisos de wp-content")

    _run_command(
        ["docker", "exec", "-u", "root", instance_name, "mkdir", "-p", "/var/www/html/wp-content/upgrade"],
        timeout=30,
    )

    _run_command(
        ["docker", "exec", "-u", "root", instance_name, "chmod", "-R", "777", "/var/www/html/wp-content"],
        timeout=90,
    )

    _append_log(instance_name, "Permisos de wp-content corregidos")


def _install_plugin(instance_name, slug, required=False):
    try:
        _append_log(instance_name, f"Validando plugin {slug}")

        is_installed = _run_wp_cli_retry(
            instance_name,
            ["plugin", "is-installed", slug],
            f"wp plugin is-installed {slug}",
            attempts=1,
            sleep_seconds=1,
            timeout=60,
            fail_hard=False,
        )

        if is_installed["code"] != 0:
            _append_log(instance_name, f"Plugin {slug} no está instalado, instalando")
            _run_wp_cli_retry(
                instance_name,
                ["plugin", "install", slug, "--activate", "--force"],
                f"wp plugin install {slug} --activate",
                attempts=1,
                sleep_seconds=2,
                timeout=120,
                fail_hard=True,
            )
            _append_log(instance_name, f"Plugin {slug} instalado y activado")
            return True, ""
        else:
            _append_log(instance_name, f"Plugin {slug} ya está instalado")

        is_active = _run_wp_cli_retry(
            instance_name,
            ["plugin", "is-active", slug],
            f"wp plugin is-active {slug}",
            attempts=1,
            sleep_seconds=1,
            timeout=60,
            fail_hard=False,
        )

        if is_active["code"] != 0:
            _append_log(instance_name, f"Plugin {slug} está inactivo, activando")
            _run_wp_cli_retry(
                instance_name,
                ["plugin", "activate", slug],
                f"wp plugin activate {slug}",
                attempts=1,
                sleep_seconds=2,
                timeout=90,
                fail_hard=True,
            )
        else:
            _append_log(instance_name, f"Plugin {slug} ya está activo")

        return True, ""
    except Exception as exc:
        warning = f"{slug}: {str(exc)}"
        _append_log(instance_name, f"Advertencia plugin: {warning}")

        if required:
            raise

        return False, warning


def _install_essential_plugins(instance_name):
    installed = []
    warnings = []

    for plugin in REQUIRED_PLUGINS:
        slug = plugin["slug"]
        ok, warning = _install_plugin(instance_name, slug, required=True)

        if ok:
            installed.append(slug)
        elif warning:
            warnings.append(warning)

    return installed, warnings


def _install_optional_plugins_background(instance_name):
    try:
        data = _get_instance(instance_name) or {}
        installed = list(data.get("plugins_installed", []))
        warnings = list(data.get("plugin_warnings", []))

        _update_instance(
            instance_name,
            optional_plugins_status="Instalando",
            optional_plugins_started_at=_now(),
        )

        for slug in OPTIONAL_PLUGIN_SLUGS:
            ok, warning = _install_plugin(instance_name, slug, required=False)

            if ok:
                installed.append(slug)
            elif warning:
                warnings.append(warning)

            _update_instance(
                instance_name,
                plugins_installed=installed,
                plugin_warnings=warnings,
            )

        try:
            _run_wp_cli_retry(
                instance_name,
                ["theme", "install", "astra", "--force"],
                "wp theme install astra",
                attempts=1,
                sleep_seconds=2,
                timeout=120,
                fail_hard=False,
            )

            _run_wp_cli_retry(
                instance_name,
                ["theme", "activate", "astra"],
                "wp theme activate astra",
                attempts=1,
                sleep_seconds=2,
                timeout=90,
                fail_hard=False,
            )
        except Exception as exc:
            warnings.append(f"astra-theme: {str(exc)}")

        _update_instance(
            instance_name,
            plugins_installed=installed,
            plugin_warnings=warnings,
            optional_plugins_status="Completado",
            optional_plugins_completed_at=_now(),
        )

        _append_log(instance_name, "Plugins opcionales finalizados")
    except Exception as exc:
        data = _get_instance(instance_name) or {}
        warnings = list(data.get("plugin_warnings", []))
        warnings.append(f"optional-background: {str(exc)}")

        _update_instance(
            instance_name,
            plugin_warnings=warnings,
            optional_plugins_status="Error",
            optional_plugins_error=f"{str(exc)}\n\n{traceback.format_exc()}",
        )


def _provision_instance(instance_name):
    data = _get_instance(instance_name)

    if not data:
        return

    instance_dir = LOCAL_INSTANCES_DIR / instance_name
    compose_path = instance_dir / "docker-compose.yml"

    try:
        _append_log(instance_name, "Inicio provisioning")

        _update_instance(
            instance_name,
            status="Configurando",
            ready=False,
            installed=False,
            installation_step="Levantando Docker",
            installation_progress=10,
            last_error="",
        )

        compose_cmd = _docker_compose_command()

        _append_log(instance_name, "Ejecutando docker compose up")
        _run_command(
            compose_cmd + ["-f", str(compose_path), "up", "-d", "db", "wordpress"],
            cwd=str(instance_dir),
            timeout=240,
        )
        _append_log(instance_name, "Docker levantado")

        _update_instance(
            instance_name,
            status="Configurando",
            installation_step="Esperando base de datos",
            installation_progress=25,
        )

        _append_log(instance_name, "Esperando MariaDB")
        _wait_mariadb(instance_name)
        _append_log(instance_name, "MariaDB lista")

        _update_instance(
            instance_name,
            status="Configurando",
            installation_step="Esperando archivos WordPress",
            installation_progress=35,
        )

        _append_log(instance_name, "Esperando archivos WordPress")
        _wait_wordpress_files(instance_name)
        _append_log(instance_name, "WordPress copiado correctamente")

        _update_instance(
            instance_name,
            status="Configurando",
            installation_step="Esperando wp-config.php",
            installation_progress=42,
        )

        _append_log(instance_name, "Esperando wp-config.php")
        _wait_wp_config(instance_name)
        _append_log(instance_name, "WP config detectado")

        _run_wp_cli_retry(
            instance_name,
            ["db", "check"],
            "wp db check",
            attempts=6,
            sleep_seconds=5,
            timeout=90,
            fail_hard=True,
        )

        is_installed = _run_wp_cli_retry(
            instance_name,
            ["core", "is-installed"],
            "wp core is-installed",
            attempts=1,
            sleep_seconds=2,
            timeout=60,
            fail_hard=False,
        )

        if is_installed["code"] != 0:
            _update_instance(
                instance_name,
                status="Instalando WordPress",
                installation_step="Instalando WordPress",
                installation_progress=55,
            )

            _run_wp_cli_retry(
                instance_name,
                [
                    "core",
                    "install",
                    f"--url={data['local_url']}",
                    f"--title={data['store_name']}",
                    f"--admin_user={data['wp_admin_user']}",
                    f"--admin_password={data['wp_admin_password']}",
                    f"--admin_email={data['email']}",
                    "--skip-email",
                ],
                "wp core install",
                attempts=2,
                sleep_seconds=5,
                timeout=180,
                fail_hard=True,
            )

        _run_wp_cli_retry(
            instance_name,
            ["core", "is-installed"],
            "wp core is-installed final",
            attempts=3,
            sleep_seconds=3,
            timeout=60,
            fail_hard=True,
        )

        _append_log(instance_name, "WordPress instalado correctamente")

        _fix_wordpress_permissions(instance_name)

        _update_instance(
            instance_name,
            status="Configurando WordPress",
            installation_step="Configurando WordPress",
            installation_progress=65,
        )

        optional_commands = [
            (["language", "core", "install", "es_ES"], "wp language core install"),
            (["language", "core", "activate", "es_ES"], "wp language core activate"),
            (["option", "update", "timezone_string", "America/El_Salvador"], "wp option timezone"),
            (["rewrite", "structure", "/%postname%/"], "wp rewrite structure"),
            (["option", "update", "default_comment_status", "closed"], "wp option comments"),
            (["option", "update", "blog_public", "1"], "wp option blog_public"),
        ]

        for args, label in optional_commands:
            _run_wp_cli_retry(
                instance_name,
                args,
                label,
                attempts=1,
                sleep_seconds=2,
                timeout=60,
                fail_hard=False,
            )

        _update_instance(
            instance_name,
            status="Instalando plugins esenciales",
            installation_step="Instalando plugins esenciales",
            installation_progress=75,
        )

        plugins_installed, plugin_warnings = _install_essential_plugins(instance_name)

        _update_instance(
            instance_name,
            status="Finalizando",
            installation_step="Finalizando",
            installation_progress=90,
            plugins_installed=plugins_installed,
            plugin_warnings=plugin_warnings,
        )

        _run_wp_cli_retry(
            instance_name,
            ["rewrite", "flush"],
            "wp rewrite flush",
            attempts=1,
            sleep_seconds=2,
            timeout=60,
            fail_hard=False,
        )

        _update_instance(
            instance_name,
            status="Activa",
            ready=True,
            installed=True,
            installation_step="Completado",
            installation_progress=100,
            installation_completed_at=_now(),
            wp_admin_url=f"{data['local_url']}/wp-admin",
            plugins_installed=plugins_installed,
            plugin_warnings=plugin_warnings,
            optional_plugins_status="Pendiente",
            last_error="",
        )

        _append_log(instance_name, "Tienda activa con plugins esenciales")

        optional_thread = threading.Thread(target=_install_optional_plugins_background, args=(instance_name,))
        optional_thread.daemon = False
        optional_thread.start()
    except Exception as exc:
        error = f"{str(exc)}\n\n{traceback.format_exc()}"

        try:
            _update_instance(
                instance_name,
                status="Error",
                ready=False,
                installed=False,
                last_error=error,
                installation_step="Error",
                installation_progress=0,
            )
            _append_log(instance_name, f"Error: {error}")
        except Exception:
            pass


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
    created_at = _now()

    payload = {
        "store_name": store_name,
        "manager_name": manager_name,
        "gender": gender,
        "email": email,
        "slug": slug,
        "instance_name": instance_name,
        "wordpress_container": instance_name,
        "database_container": f"{instance_name}_db",
        "database_name": database_name,
        "database_user": database_user,
        "database_password": database_password,
        "wp_admin_user": wp_admin_user,
        "wp_admin_password": wp_admin_password,
        "local_port": local_port,
        "local_url": local_url,
        "wp_admin_url": f"{local_url}/wp-admin",
        "plugins_installed": [],
        "plugin_warnings": [],
        "optional_plugins_status": "Pendiente",
        "optional_plugins_error": "",
        "status": "Configurando",
        "ready": False,
        "installed": False,
        "installation_step": "Configurando",
        "installation_progress": 5,
        "last_error": "",
        "installation_logs": [],
        "type": "woocommerce",
        "environment": "local",
        "created_at": created_at,
        "updated_at": created_at,
        "installation_completed_at": "",
    }

    get_db().collection("instancias").document(instance_name).set(payload)

    try:
        compose_content = _build_compose_content(
            instance_name=instance_name,
            db_name=database_name,
            db_user=database_user,
            db_password=database_password,
            local_port=local_port,
        )

        _write_compose_file(instance_name, compose_content)

        thread = threading.Thread(target=_provision_instance, args=(instance_name,))
        thread.daemon = False
        thread.start()

        return {
            "ok": True,
            "message": "Creación iniciada. Se está instalando WordPress y plugins esenciales.",
            "instance_name": instance_name,
        }
    except Exception as exc:
        error = f"No se pudo preparar el entorno local: {str(exc)}"

        _update_instance(
            instance_name,
            status="Error",
            ready=False,
            installed=False,
            last_error=error,
            installation_step="Error",
            installation_progress=0,
        )

        return {
            "ok": False,
            "message": error,
        }