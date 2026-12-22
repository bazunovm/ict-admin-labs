from fastapi import FastAPI

app = FastAPI(title="Task API", version="1.1.0")


@app.get("/")
def root():
    return {"service": "task-api", "version": "1.1.0"}


@app.get("/tasks")
def get_tasks():
    return [
        {"id": 1, "title": "Configure monitoring", "status": "done"},
        {"id": 2, "title": "Prepare release", "status": "in_progress"},
    ]
