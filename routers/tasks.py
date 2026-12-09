from database import get_db
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from security import verify_token
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["Tasks"])

@router.get("/tasks")
def get_tasks(username: str = Depends(verify_token)):
    connection = get_db()
    cursor = connection.cursor()

    cursor.execute("SELECT id, task, is_done FROM tasks")
    rows = cursor.fetchall()

    connection.close()

    task = []
    for row in rows:
        task.append({
            "id": row[0], 
            "task": row[1],
            "is_done": row[2]
        })

    return task

class TaskInput(BaseModel):
    task: str

@router.post("/add_task")
def add_task(new_task: TaskInput, username: str = Depends(verify_token)):
    connection = get_db()
    cursor = connection.cursor()

    cursor.execute("INSERT INTO tasks (task, is_done) VALUES (%s, 0)", (new_task.task,))

    connection.commit()
    connection.close()

    return {"message": f"Successfully added {new_task.task}!"}

@router.put("/tasks/{task_id}/done")
def mark_done(task_id: int):
    connection = get_db()
    cursor = connection.cursor()

    cursor.execute("UPDATE tasks SET is_done = 1 WHERE id = %s", (task_id,))

    connection.commit()
    connection.close()

    return {"message": f"Task {task_id} marked as done!"}

@router.get("/todo", response_class=HTMLResponse)
def serve_todo_page():
    with open("Templates/todo.html", "r", encoding="utf-8") as f:
        return f.read()

@router.delete("/tasks/{task_id}")
def delete_task(task_id: int):
    connection = get_db()
    cursor = connection.cursor()

    cursor.execute("DELETE FROM tasks WHERE id = %s", (task_id,))

    connection.commit()
    connection.close()

    return {"message": f"Task {task_id} deleted!"}
