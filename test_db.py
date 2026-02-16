"""Тестовый скрипт для проверки базы данных"""
import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from db_models import User, Survey, Question, Response, Answer, GroupEnum, Base

load_dotenv()
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./survey_bot.db")

# Создаем подключение
engine = create_engine(DATABASE_URL, echo=True)
Base.metadata.create_all(engine)
SessionLocal = sessionmaker(bind=engine)

def test_database():
    print("=" * 60)
    print("ТЕСТИРОВАНИЕ БАЗЫ ДАННЫХ")
    print("=" * 60)
    
    session = SessionLocal()
    
    # 1. Проверяем пользователей
    users = session.query(User).all()
    print(f"\n📊 Пользователей в БД: {len(users)}")
    for user in users:
        print(f"  - User ID: {user.user_id}")
    
    # 2. Проверяем опросы
    surveys = session.query(Survey).all()
    print(f"\n📋 Опросов в БД: {len(surveys)}")
    for survey in surveys:
        print(f"  - {survey.name} (ID: {survey.id})")
    
    # 3. Проверяем вопросы
    questions = session.query(Question).all()
    print(f"\n❓ Вопросов в БД: {len(questions)}")
    for q in questions[:5]:  # Показываем первые 5
        print(f"  - Q{q.id}: {q.text[:50]}...")
    if len(questions) > 5:
        print(f"  ... и еще {len(questions) - 5} вопросов")
    
    # 4. Проверяем ответы
    responses = session.query(Response).all()
    print(f"\n💬 Ответов в БД: {len(responses)}")
    
    # 5. Детальная информация об ответах
    if responses:
        print("\n📝 Детали ответов:")
        for resp in responses[:10]:  # Первые 10 ответов
            answer = session.query(Answer).filter_by(id=resp.answer_id).first()
            question = session.query(Question).filter_by(id=resp.question_id).first()
            print(f"  User {resp.user_id}, Группа {resp.variant_group.value if resp.variant_group else 'N/A'}, "
                  f"Q{resp.question_id}: {answer.answer_text if answer else 'N/A'}")
            if resp.raw:
                print(f"    Raw: {resp.raw}")
        if len(responses) > 10:
            print(f"  ... и еще {len(responses) - 10} ответов")
    
    # 6. Статистика по группам
    group_a = session.query(Response).filter_by(variant_group=GroupEnum.A).count()
    group_b = session.query(Response).filter_by(variant_group=GroupEnum.B).count()
    print(f"\n🎯 Распределение по группам:")
    print(f"  Группа A: {group_a} ответов")
    print(f"  Группа B: {group_b} ответов")
    
    session.close()
    print("\n" + "=" * 60)
    print("✅ Проверка завершена")
    print("=" * 60)

if __name__ == "__main__":
    test_database()
