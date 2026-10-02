from flask import Flask, app, request

app = Flask(__name__)

@app.route("/debug", methods=["POST"])
def debug():
    return {
        "remote_addr": request.remote_addr,
        "x_forwarded_for": request.headers.get("X-Forwarded-For"),
        "x_real_ip": request.headers.get("X-Real-IP"),
        "host": request.host
    }