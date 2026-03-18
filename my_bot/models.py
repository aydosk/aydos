from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    Boolean,
    ForeignKey,
    JSON,
    func,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(String, nullable=True, unique=True)
    email = Column(String, nullable=False, unique=True)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=True)
    role = Column(String, nullable=False)  # teacher/student
    created_at = Column(DateTime, server_default=func.now())

    student_results = relationship('StudentTestResult', back_populates='student')


class Test(Base):
    __tablename__ = 'tests'

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    access_code = Column(String(6), nullable=False, unique=True, index=True)
    teacher_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    key_answers = Column(JSON, nullable=False)
    deadline = Column(DateTime, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    teacher = relationship('User')
    results = relationship('StudentTestResult', back_populates='test')


class StudentTestResult(Base):
    __tablename__ = 'student_test_results'

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey('users.id'), nullable=False)
    test_id = Column(Integer, ForeignKey('tests.id'), nullable=False)
    answers = Column(JSON, nullable=False)
    score = Column(Float, nullable=False)
    correct = Column(Integer, nullable=False)
    incorrect = Column(Integer, nullable=False)
    passed = Column(Boolean, default=False)
    created_at = Column(DateTime, server_default=func.now())

    student = relationship('User', back_populates='student_results')
    test = relationship('Test', back_populates='results')
