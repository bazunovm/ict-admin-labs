import os
import secrets

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

app = FastAPI(title="Task API", version="1.2.0")

API_TOKEN = os.getenv("API_TOKEN", "dev-token")
security = HTTPBearer()


@app.get("/")
def root():
    return {"service": "task-api", "version": "1.2.0"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/tasks")
def get_tasks(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    if not secrets.compare_digest(credentials.credentials, API_TOKEN):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API token",
        )

    tasks = [
        {"id": 1, "title": "Configure monitoring", "status": "done"},
        {"id": 2, "title": "Prepare release", "status": "in_progress"},
    ]

    return {
        "items": tasks,
        "count": len(tasks),
    }
