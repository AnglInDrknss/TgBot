"""Модели SQLAlchemy для базы данных опросов.

Этот файл содержит определения таблиц для:
- Пользователи (users)
- Опросы (surveys)  
- Вопросы (questions)
- Ответы (answers)
- Связи ответов с вопросами (responses)
"""
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    Text,
    TIMESTAMP,
    ForeignKey,
    UniqueConstraint,
    Float,
    JSON,
    func,
    Enum,
    CheckConstraint,
)

from sqlalchemy.orm import declarative_base
from sqlalchemy import create_engine
import os
from enum import Enum as PyEnum
from dotenv import load_dotenv

load_dotenv()

Base = declarative_base()


class GroupEnum(PyEnum):
    """Перечисление групп для A/B тестирования."""
    A = "A"
    B = "B"


class User(Base):
    """Таблица пользователей Telegram."""
    __tablename__ = "users"
    user_id = Column(BigInteger, primary_key=True)  # Telegram user ID
    variant_group = Column(Enum(GroupEnum), nullable=True)  # Группа A/B тестирования


class Survey(Base):
    """Таблица опросов."""
    __tablename__ = "surveys"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(Text, nullable=False)
    description = Column(Text)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())


class Question(Base):
    """Таблица вопросов в опросах."""
    __tablename__ = "questions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    survey_id = Column(Integer, ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False)
    text = Column(Text, nullable=False)
    question_type = Column(Text, nullable=False, default="text")
    meta = Column(JSON)  # Дополнительные метаданные
    position = Column(Integer, default=0)  # Порядок отображения


class Response(Base):
    """Таблица ответов пользователей на вопросы."""
    __tablename__ = "responses"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    variant_group = Column(Enum(GroupEnum), nullable=False)  # Группа A или B
    answer_id = Column(Integer, ForeignKey("answers.id", ondelete="SET NULL"))
    timestamp_start = Column(TIMESTAMP(timezone=True))  # Время начала ответа
    timestamp_end = Column(TIMESTAMP(timezone=True))    # Время завершения ответа
    survey_id = Column(Integer, ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False)
    raw = Column(JSON)  # Сырые данные ответа для анализа


class Answer(Base):
    """Таблица текстовых ответов."""
    __tablename__ = "answers"
    id = Column(Integer, primary_key=True, autoincrement=True)
    answer_text = Column(Text, nullable=False)


def create_tables_from_models(database_url: str = None):
    """Создать все таблицы в базе данных."""
    url = database_url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL не установлена")
    engine = create_engine(url)
    Base.metadata.create_all(engine)


if __name__ == "__main__":
    create_tables_from_models()
