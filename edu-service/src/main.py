import os
import uvicorn

from src.common.settings import APP_PORT


if __name__ == "__main__":
    uvicorn.run("src.app.app:app", host=os.getenv("API_HOST", "127.0.0.1"), port=APP_PORT)
