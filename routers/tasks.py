from database import get_db
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from security import verify_token
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["Tasks"])

@router.get("/tasks")
def get_tasks(user_id: int = Depends(verify_token)):
    connection = get_db()
    cursor = connection.cursor()

    cursor.execute("SELECT id, task, is_done FROM tasks WHERE user_id = %s", (user_id,))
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
def add_task(new_task: TaskInput, user_id: int = Depends(verify_token)):
    connection = get_db()
    cursor = connection.cursor()

    cursor.execute("INSERT INTO tasks (task, is_done, user_id) VALUES (%s, 0, %s)", (new_task.task, user_id))

    connection.commit()
    connection.close()

    return {"message": f"Successfully added {new_task.task}!"}

@router.put("/tasks/{task_id}/done")
def mark_done(task_id: int, user_id: int = Depends(verify_token)):
    connection = get_db()
    cursor = connection.cursor()

    cursor.execute("UPDATE tasks SET is_done = 1 WHERE id = %s AND user_id = %s", (task_id, user_id))

    if cursor.rowcount == 0:
        connection.close()
        raise HTTPException(status_code=404, detail="Task not found")

    connection.commit()
    connection.close()

    return {"message": f"Task {task_id} marked as done!"}

@router.get("/todo", response_class=HTMLResponse)
def serve_todo_page():
    with open("Templates/todo.html", "r", encoding="utf-8") as f:
        return f.read()

@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, user_id: int = Depends(verify_token)):
    connection = get_db()
    cursor = connection.cursor()

    cursor.execute("DELETE FROM tasks WHERE id = %s AND user_id = %s", (task_id, user_id))

    if cursor.rowcount == 0:
        connection.close()
        raise HTTPException(status_code=404, detail="Task not found")

    connection.commit()
    connection.close()

    return {"message": f"Task {task_id} deleted!"}

@router.get("/stats")
def get_stats(user_id: int = Depends(verify_token)):
    connection = get_db()
    cursor = connection.cursor()

    cursor.execute("SELECT users.username, COUNT(tasks.id) FROM users LEFT JOIN tasks ON users.id = tasks.user_id GROUP BY users.username ORDER BY COUNT(tasks.id) DESC")
    rows = cursor.fetchall()

    connection.close()

    results = []

    for row in rows:
        stats = {"username": row[0],
                 "total_tasks": row[1]}
        results.append(stats)

    return results