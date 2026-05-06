# logs.py
import subprocess

from flask import Blueprint, Response
from firebase_admin import firestore

logs_bp = Blueprint('logs', __name__)
db = firestore.client()

@logs_bp.route('/instances/logs-data/<instance_name>')
def stream_logs(instance_name):
    def generate():
        try:
            instance_query = db.collection("instancias").where("instance_name", "==", instance_name).limit(1).stream()
            instance_doc = next(instance_query, None)

            if not instance_doc:
                yield f"data: Error: Instancia '{instance_name}' no encontrada\n\n"
                return

            instance_data = instance_doc.to_dict()
            container_name = instance_data.get("instance_name", instance_name)
            process = subprocess.Popen(
                ["docker", "logs", "-f", container_name],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True
            )

            for line in iter(process.stdout.readline, ""):
                yield f"data: {line}\n\n"

        except Exception as e:
            yield f"data: Error: {str(e)}\n\n"

    return Response(generate(), mimetype='text/event-stream')
