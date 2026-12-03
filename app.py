
from flask import Flask, jsonify

app = Flask(__name__)


@app.route("/")
def home():
    return jsonify({
        "message": "DevTrack application is running!"
    })


@app.route("/healthz")
def health():
    return jsonify({
        "status": "healthy"
    }), 200


@app.route("/readyz")
def ready():
    return jsonify({
        "status": "ready"
    }), 200


@app.route("/health")
def health_check():
    return jsonify({
        "status": "healthy"
    }), 200


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
