import os
import uuid
from datetime import datetime, timedelta
from typing import Optional, List

import pandas as pd
from fastapi import FastAPI, Depends, HTTPException, status, File, UploadFile
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from passlib.context import CryptContext
from jose import JWTError, jwt

from models import Base, User, Test, StudentTestResult
from grading import score_report, get_grade, rasch_prob

SECRET_KEY = os.getenv('JWT_SECRET', 'supersecretkey123')
ALGORITHM = 'HS256'
ACCESS_TOKEN_EXPIRE_MINUTES = 60

DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql+psycopg2://postgres:pass@localhost:5432/mybot')

engine = create_engine(DATABASE_URL, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base.metadata.create_all(bind=engine)

pwd_context = CryptContext(schemes=['bcrypt'], deprecated='auto')

app = FastAPI(title='Rasch Testing System')

oauth2_scheme = OAuth2PasswordBearer(tokenUrl='auth/login')


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password):
    return pwd_context.hash(password)


def get_user(db, email: str):
    stmt = select(User).where(User.email == email)
    return db.execute(stmt).scalars().first()


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({'exp': expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme), db=Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail='Could not validate credentials',
        headers={'WWW-Authenticate': 'Bearer'},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        subject = payload.get('sub')
        if not isinstance(subject, str):
            raise credentials_exception
        user_id: int = int(subject)
    except (JWTError, ValueError, TypeError):
        raise credentials_exception
    user = db.get(User, user_id)
    if user is None:
        raise credentials_exception
    return user


@app.post('/auth/register')
def register(email: str, password: str, full_name: str, role: str, db=Depends(get_db)):
    if role not in ['teacher', 'student']:
        raise HTTPException(status_code=400, detail='Invalid role')
    hashed_password = get_password_hash(password)
    user = User(email=email, hashed_password=hashed_password, full_name=full_name, role=role)
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail='Email already registered')
    return {'id': user.id, 'email': user.email, 'role': user.role}


@app.post('/auth/login')
def login(email: str, password: str, db=Depends(get_db)):
    stmt = select(User).where(User.email == email)
    user = db.execute(stmt).scalars().first()
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Incorrect credentials')
    token = create_access_token({'sub': str(user.id), 'role': user.role})
    return {'access_token': token, 'token_type': 'bearer'}


@app.post('/teacher/tests/create')
def create_test(
    teacher_id: int,
    title: str,
    answer_key: dict,
    deadline: Optional[datetime],
    db=Depends(get_db),
    current_user=Depends(get_current_user),
):
    if current_user.role != 'teacher':
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Only teachers can create tests')
    access_code = str(uuid.uuid4().int)[:6]
    test = Test(
        title=title,
        teacher_id=teacher_id,
        key_answers=answer_key,
        deadline=deadline,
        access_code=access_code,
    )
    db.add(test)
    db.commit()
    db.refresh(test)
    return {'id': test.id, 'access_code': access_code, 'title': title, 'deadline': deadline}


@app.post('/student/tests/submit')
def submit_test(student_id: int, access_code: str, answers: dict, db=Depends(get_db), current_user=Depends(get_current_user)):
    if current_user.role != 'student':
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Only students can submit tests')
    if current_user.id != student_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Cannot submit for another student')
    stmt = select(Test).where(Test.access_code == access_code)
    test = db.execute(stmt).scalars().first()
    if not test:
        raise HTTPException(status_code=404, detail='Test code not found')
    # расчет по ключу
    key = test.key_answers
    total = 0.0
    correct = 0
    incorrect = 0
    for q, student_ans in answers.items():
        correct_ans = key.get(q)
        if correct_ans is None:
            continue
        if student_ans == correct_ans:
            correct += 1
        else:
            incorrect += 1
    total = (correct / max(1, len(key))) * 100

    grade_data = score_report(total, 100)
    # запись результата в базу
    result = StudentTestResult(
        student_id=student_id,
        test_id=test.id,
        answers=answers,
        score=total,
        correct=correct,
        incorrect=incorrect,
        passed=(total >= 46),
    )
    db.add(result)
    db.commit()
    db.refresh(result)
    return {
        'result': grade_data,
        'details': {'correct': correct, 'incorrect': incorrect, 'items': len(key)},
    }


@app.get('/teacher/tests/{test_id}/analytics')
def test_analytics(test_id: int, db=Depends(get_db), current_user=Depends(get_current_user)):
    if current_user.role != 'teacher':
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Only teachers can view analytics')
    stmt = select(Test).where(Test.id == test_id)
    test = db.execute(stmt).scalars().first()
    if not test:
        raise HTTPException(status_code=404, detail='Test not found')

    # данные для rapport
    rows = []
    for result in test.results:
        rows.append({
            'student_id': result.student_id,
            'score': result.score,
            'grade': get_grade(result.score),
            'correct': result.correct,
            'incorrect': result.incorrect,
        })
    df = pd.DataFrame(rows)
    if df.empty:
        return {'test_id': test_id, 'message': 'Нет результатов'}

    stats = {
        'count': len(df),
        'mean': float(df['score'].mean()),
        'min': float(df['score'].min()),
        'max': float(df['score'].max()),
        'std': float(df['score'].std()),
    }
    # расхождение критериев модели Раша: логит на каждом вопросе (пример)
    item_difficulty = {q: float(1 - sum(result.answers.get(q) == key_val for result in test.results if q in result.answers) / max(1, len(test.results))) for q, key_val in test.key_answers.items()}

    return {'test_id': test_id, 'stats': stats, 'item_difficulty': item_difficulty}


@app.get('/teacher/tests/{test_id}/group_report')
def group_report(test_id: int, db=Depends(get_db), current_user=Depends(get_current_user)):
    if current_user.role != 'teacher':
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Only teachers can export reports')
    stmt = select(Test).where(Test.id == test_id)
    test = db.execute(stmt).scalars().first()
    if not test:
        raise HTTPException(status_code=404, detail='Test not found')

    rows = []
    for result in test.results:
        rows.append({
            'student': result.student.full_name or result.student.email,
            'score': result.score,
            'grade': get_grade(result.score),
            'correct': result.correct,
            'incorrect': result.incorrect,
            'submitted': result.created_at.isoformat(),
        })

    if not rows:
        raise HTTPException(status_code=404, detail='No results yet')

    df = pd.DataFrame(rows)
    filename = f'group_report_{test_id}.xlsx'
    df.to_excel(filename, index=False)
    return FileResponse(filename, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', filename=filename)


@app.post('/teacher/tests/{test_id}/upload_key')
def upload_key(test_id: int, file: UploadFile = File(...), db=Depends(get_db)):
    test = db.get(Test, test_id)
    if not test:
        raise HTTPException(status_code=404, detail='Test not found')
    # пример читки 1 колонка вопрос=answer
    content = file.file.read().decode('utf-8')
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    key = {}
    for line in lines:
        if '\t' in line or ',' in line:
            sep = '\t' if '\t' in line else ','
            parts = line.split(sep)
            if len(parts) >= 2:
                key[parts[0]] = parts[1]
    test.key_answers = key
    db.commit()
    return {'test_id': test_id, 'updated_key_count': len(key)}
