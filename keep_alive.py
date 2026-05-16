from flask import Flask
from threading import Thread

app = Flask('')

@app.route('/')
def home():
    return "¡El bot de empleo remoto de David está despierto y funcionando!"

def run():
    app.run(host='0.0.0.0', port=8080)

def keep_alive():
    t = Thread(target=run)
    t.start()
