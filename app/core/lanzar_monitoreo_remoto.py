import paramiko

def iniciar_monitoreo_remoto():
    host = "5.161.80.186"
    user = "root"
    password = "8m6Dp,ME#^YkDvq"

    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    try:
        ssh.connect(hostname=host, username=user, password=password)
        comando = "cd /root/scripts && nohup bash iniciar_monitoreo.sh > monitoreo.log 2>&1 &"
        ssh.exec_command(comando)
        print("Monitoreo remoto iniciado.")
    except Exception as e:
        print(f"Error al iniciar monitoreo remoto: {e}")
    finally:
        ssh.close()
