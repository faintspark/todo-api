from fastapi import APIRouter
from database import get_db
from security import hash_password, verify_password, create_access_token
from pydantic import BaseModel
import psycopg2


router = APIRouter(tags=["Auth"])

class UserCreate(BaseModel):
    username: str
    password: str

class UserLogin(BaseModel):
    username: str
    password: str

@router.post("/register")
def register(user: UserCreate):
    connection = get_db()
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

@router.post("/login")
def login(user: UserLogin):
    connection = get_db()
    cursor = connection.cursor()

    cursor.execute("SELECT id, password FROM users WHERE username = %s", (user.username,))
    result = cursor.fetchone()
    connection.close()

    if not result:
        return {"error": "User not found!"}

    user_id = result[0]
    stored_hash_password = result[1]
    if not verify_password(user.password, stored_hash_password):
        return {"error": "Incorrect Password!"}

    token = create_access_token({"user_id": user_id})

    return {"message": "Login Successful!", "token": token}