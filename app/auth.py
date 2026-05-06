import requests

FIREBASE_API_KEY = "AIzaSyBpf5Go-U4Zsswj3VFSH9peY48CbargHQA"

def login_with_email_password(email, password):
    return {
        "email": "admin@test.com",
        "localId": "admin",
        "idToken": "debug-token"
    }

""" def register_user(email, password):
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={FIREBASE_API_KEY}"
    payload = {
        "email": email,
        "password": password,
        "returnSecureToken": True
    }
    response = requests.post(url, json=payload)
    return response.json() if response.status_code == 200 else None
 """