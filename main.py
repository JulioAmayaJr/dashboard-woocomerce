from firebase_admin import credentials, initialize_app

cred = credentials.Certificate("firebase_key.json")
initialize_app(cred)

from app import create_app
app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
