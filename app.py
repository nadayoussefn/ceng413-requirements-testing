"""Entry point. Gunicorn runs `app:app` (see Dockerfile)."""
import os

from devtrack import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8080")))
