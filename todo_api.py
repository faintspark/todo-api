from fastapi import FastAPI
from routers import auth, tasks
from database import create_table
from fastapi.responses import HTMLResponse
app = FastAPI()

@app.on_event("startup")
def on_startup():
    create_table()

app.include_router(auth.router)
app.include_router(tasks.router)

@app.get("/", response_class=HTMLResponse)
def read_root():
    with open("Templates/todo.html", "r", encoding="utf-8") as f:
        return f.read()