import os
import random
import string
import requests
import psycopg2
import datetime
from openai import OpenAI
from bs4 import BeautifulSoup
from pydantic import BaseModel
from jose import jwt, JWTError
from passlib.context import CryptContext
from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
app = FastAPI()
scheduler = BackgroundScheduler()

def test_ping():
    print("Ping!", flush=True)

scheduler.add_job(test_ping, "cron", hour=12, minute=9)

@app.on_event("startup")
def start_scheduler():
    scheduler.start()

@app.on_event("shutdown")
def stop_scheduler():
    scheduler.shutdown()

SECRET_KEY = "musa_ultra_secret_key"
ALGORITHM = "HS256"

client = OpenAI(
    api_key=os.environ.get("GROQ_API_KEY"),
    base_url="https://api.groq.com/openai/v1"
)

security = HTTPBearer()

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("username")
        if username is None:
            raise HTTPException(status_code=401, detail="Invalid token")
        return username
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str):
    return pwd_context.hash(password)

def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.datetime.utcnow() + datetime.timedelta(hours=2)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

DATABASE_URL = os.environ.get("DATABASE_URL")

if not DATABASE_URL:
    print("Warning: DATABASE_URL not set. Make sure to add it in Railway.")

def create_table():
    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id SERIAL PRIMARY KEY,
            task TEXT,
            is_done INTEGER DEFAULT 0
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username TEXT UNIQUE,
            password TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS urls (
            id SERIAL PRIMARY KEY,
            short_code TEXT UNIQUE,
            original_url TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS leads (
            id SERIAL PRIMARY KEY,
            company_name TEXT UNIQUE,
            email TEXT,
            website TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS habits (
            id SERIAL PRIMARY KEY,
            name TEXT UNIQUE,
            streak INTEGER DEFAULT 0,
            last_done TEXT
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS books (
            title TEXT UNIQUE,
            price TEXT
        )
    """)

    conn.commit()
    cur.close()
    conn.close()

@app.get("/", response_class=HTMLResponse)
def read_root():
    with open("Templates/todo.html", "r", encoding="utf-8") as f:
        return f.read()

@app.get("/tasks")
def get_tasks(username: str = Depends(verify_token)):
    connection = psycopg2.connect(DATABASE_URL)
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

@app.post("/add_task")
def add_task(new_task: TaskInput, username: str = Depends(verify_token)):
    connection = psycopg2.connect(DATABASE_URL)
    cursor = connection.cursor()

    cursor.execute("INSERT INTO tasks (task, is_done) VALUES (%s, 0)", (new_task.task,))

    connection.commit()
    connection.close()

    return {"message": f"Successfully added {new_task.task}!"}

class UserCreate(BaseModel):
    username: str
    password: str

class UserLogin(BaseModel):
    username: str
    password: str

@app.put("/tasks/{task_id}/done")
def mark_done(task_id: int):
    connection = psycopg2.connect(DATABASE_URL)
    cursor = connection.cursor()

    cursor.execute("UPDATE tasks SET is_done = 1 WHERE id = %s", (task_id,))

    connection.commit()
    connection.close()

    return {"message": f"Task {task_id} marked as done!"}

@app.get("/todo", response_class=HTMLResponse)
def serve_todo_page():
    with open("Templates/todo.html", "r", encoding="utf-8") as f:
        return f.read()

@app.delete("/tasks/{task_id}")
def delete_task(task_id: int):
    connection = psycopg2.connect(DATABASE_URL)
    cursor = connection.cursor()

    cursor.execute("DELETE FROM tasks WHERE id = %s", (task_id,))

    connection.commit()
    connection.close()

    return {"message": f"Task {task_id} deleted!"}

@app.get("/setup_db")
def setup_db():
    try:
        create_table()
        return {"message": "Databade and table created successfully!"}
    except Exception as e:
        return {"error": str(e)}

@app.post("/register")
def register(user: UserCreate):
    connection = psycopg2.connect(os.environ.get("DATABASE_URL"))
    cursor = connection.cursor()

    hashed_pw = hash_password(user.password)

    try:
        cursor.execute(
            "INSERT INTO users (username, password) VALUES (%s, %s)",
            (user.username, hashed_pw)
        )
        connection.commit()
        return {"message": "User registered successfully!"}
    except psycopg2.errors.UniqueViolation:
        connection.rollback()
        return {"error": "username already exists!"}
    finally:
        connection.close()

@app.post("/login")
def login(user: UserLogin):
    connection = psycopg2.connect(os.environ.get("DATABASE_URL"))
    cursor = connection.cursor()

    cursor.execute("SELECT password FROM users WHERE username = %s", (user.username,))
    result = cursor.fetchone()
    connection.close()

    if not result:
        return {"error": "User not found!"}

    stored_hash_password = result[0]
    if not verify_password(user.password, stored_hash_password):
        return {"error": "Incorrect Password!"}

    token = create_access_token({"username": user.username})

    return {"message": "Login Successful!", "token": token}

class URLCreate(BaseModel):
    url: str

@app.post("/shorten")
def shorten(data: URLCreate):
    short_code = "".join(random.choices(string.ascii_letters + string.digits, k=5))

    connection = psycopg2.connect(os.environ.get("DATABASE_URL"))
    cursor = connection.cursor()

    cursor.execute(
        "INSERT INTO urls (short_code, original_url) VALUES (%s, %s)",
        (short_code, data.url)
    )
    connection.commit()
    connection.close()

    base_url = "https://todo-api-production-750858a8.up.railway.app/"
    return {"short_url": f"{base_url}{short_code}"}

@app.get("/leads")
def get_leads(username: str = Depends(verify_token)):
    connection = psycopg2.connect(os.environ.get("DATABASE_URL"))
    cursor = connection.cursor()

    cursor.execute("SELECT company_name, email, website FROM leads")
    rows = cursor.fetchall()
    connection.close()

    lead_list = []

    for row in rows:
        lead_list.append({
            "company": row[0],
            "email": row[1],
            "website": row[2]
        })
    return lead_list

class TextToSummarize(BaseModel):
    text: str

@app.post("/summarize")
def summarize_text(data: TextToSummarize):
    try:
        response = client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[
                {"role": "system", "content": "You are a helpful assistant that summarizes text concisely"},
                {"role": "user", "content": f"Please summarize this: {data.text}"}
            ]
        )

        summary = response.choices[0].message.content
        return {"summary": summary}
    except Exception as e:
        return {"error": str(e)}

class LeadSearchRequest(BaseModel):
    Search_term: str

@app.post("/scrape_leads")
def scrape_leads(request: LeadSearchRequest):
    url = "http://quotes.toscrape.com"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

    try:
        response = requests.get(url, headers=headers)
        soup = BeautifulSoup(response.text, "html.parser")

        items = soup.find_all("div", class_="quote")

        connection = psycopg2.connect(os.environ.get("DATABASE_URL"))
        cursor = connection.cursor()

        saved_count = 0

        for item in items[:5]:
            company_name = item.find("small", class_="author").text.strip()
            email = company_name.lower().replace(" ",".") + "@example.com"
            website = f"https://www.{email.split('@')[0]}.com"

            cursor.execute("""
                INSERT INTO leads (company_name, email, website)
                VALUES (%s, %s, %s)
                ON CONFLICT (company_name) DO NOTHING
            """, (company_name, email, website))

            saved_count += 1

        connection.commit()
        connection.close()

        return {"message": f"Scraping complete. Processed {saved_count} leads."}

    except Exception as e:
        return {"error": str(e)}

class HabitCreate(BaseModel):
    name: str

@app.post("/habits")
def create_habit(data: HabitCreate):
    connection = psycopg2.connect(os.environ.get("DATABASE_URL"))
    cursor = connection.cursor()

    cursor.execute("INSERT INTO habits (name) VALUES (%s)", (data.name,))

    connection.commit()
    connection.close()

    return {"message": "Task successfully added to database!"}

@app.put("/habits/{name}/complete")
def complete(name: str):
    connection = psycopg2.connect(os.environ.get("DATABASE_URL"))
    cursor = connection.cursor()

    cursor.execute("SELECT name, last_done, streak FROM habits WHERE name = %s", (name,))
    row = cursor.fetchone()

    today = str(datetime.date.today())
    yesterday = str(datetime.date.today() - datetime.timedelta(days=1))

    habit_name = row[0]
    last_done = row[1]
    streak = row[2]

    if last_done == today:
        return {"messgae": "You have already completed this task today!"}

    elif last_done == yesterday:
        last_done = today
        streak += 1

    else:
        last_done = today
        streak = 1
     
    cursor.execute("UPDATE habits SET last_done = %s, streak = %s WHERE name = %s", (last_done, streak, habit_name))

    connection.commit()
    connection.close()

    return {"message": f"Completed {habit_name}! Streak is now {streak}."}

@app.get("/habits")
def get_habits(username: str = Depends(verify_token)):
    connection = psycopg2.connect(os.environ.get("DATABASE_URL"))
    cursor = connection.cursor()

    cursor.execute("SELECT id, name, streak, last_done FROM habits")
    rows = cursor.fetchall()

    habits = []

    for row in rows:
        habits.append({"id": row[0], "name": row[1], "streak": row[2], "last_done": row[3]})

    return habits

@app.post("/scrape_books")
def scrape_books():
    connection = psycopg2.connect(os.environ.get("DATABASE_URL"))
    cursor =  connection.cursor()

    total_books = 0

    for page in range(1, 4):
        url = f"https://books.toscrape.com/catalogue/page-{page}.html"

        headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    }

        response = requests.get(url, headers=headers)

        soup = BeautifulSoup(response.text, "html.parser")

        books = soup.find_all("article", class_="product_pod")

        for book in books:

            title = book.find("h3").find("a")["title"]
            price = book.find("p", class_="price_color").text.strip()

            cursor.execute("INSERT INTO books (title, price) VALUES (%s, %s) ON CONFLICT (title) DO NOTHING", (title, price))

            total_books += 1
            
    connection.commit()
    connection.close()

    return {"message": f"Successfully added {total_books} books to database!"}

@app.get("/books")
def get_books():
    connection = psycopg2.connect(os.environ.get("DATABASE_URL"))
    cursor = connection.cursor()

    cursor.execute("SELECT title, price FROM books")
    rows = cursor.fetchall()

    all_books = []

    for row in rows:
        all_books.append({"title": row[0], "price": row[1]})

    connection.close()

    return all_books

@app.get("/{code}")
def redirect_url(code: str):
    connection = psycopg2.connect(os.environ.get("DATABASE_URL"))
    cursor = connection.cursor()

    cursor.execute(
        "SELECT original_url FROM urls WHERE short_code = %s",
        (code,)
    )
    result = cursor.fetchone()
    connection.close()

    if result:
        return RedirectResponse(url=result[0])
    else:
        return {"error": "URL not found"}

    