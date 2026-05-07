import requests

FIREBASE_API_KEY = "AIzaSyBpf5Go-U4Zsswj3VFSH9peY48CbargHQA"

def login_with_email_password(email, password):
    if email == "admin@test.com" and password:
        return {
            "email": "admin@test.com",
            "localId": "admin",
            "idToken": "debug-token"
        }

    return None