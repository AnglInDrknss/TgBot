"""Generate test data for both A and B groups."""
import random
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from db_models import Answer, User, GroupEnum, Base, Survey, Question, Response
import os
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./survey_bot.db")

engine = create_engine(DATABASE_URL, echo=False)
Base.metadata.create_all(engine)
SessionLocal = sessionmaker(bind=engine)

SCENARIOS = [
    {"id": 1, "answers": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]},  # Numeric
    {"id": 2, "answers": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]},  # Numeric
    {"id": 3, "answers": ["yes", "no"]},  # Yes/No
    {"id": 4, "answers": ["yes", "no"]},
    {"id": 5, "answers": ["yes", "no"]},
    {"id": 6, "answers": ["yes", "no"]},
    {"id": 7, "answers": ["yes", "no"]},
    {"id": 8, "answers": ["yes", "no"]},
    {"id": 9, "answers": [500, 1000, 1500, 2000, 5000, 10000, 15000]},  # Price
    {"id": 10, "answers": ["yes", "no"]},
    {"id": 11, "answers": ["yes", "no"]},
    {"id": 12, "answers": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]},  # Numeric
    {"id": 13, "answers": ["yes", "no"]},
    {"id": 14, "answers": [5, 10, 15, 30, 60, 120]},  # Minutes
    {"id": 15, "answers": ["yes", "no"]},
    {"id": 16, "answers": ["yes", "no"]},
    {"id": 17, "answers": ["Telegram", "WhatsApp", "Signal", "Viber"]},  # Messenger
    {"id": 18, "answers": ["yes", "no"]},
    {"id": 19, "answers": [40000, 80000, 120000, 160000, 200000, 250000]},  # Salary
    {"id": 20, "answers": ["yes", "no"]},
    {"id": 21, "answers": [100, 200, 350, 500, 750, 1000]},  # Coupon
    {"id": 22, "answers": ["yes", "no"]},
    {"id": 23, "answers": ["yes", "no"]},
    {"id": 24, "answers": ["Красный", "Зеленый", "Синий", "Желтый"]},  # Control
]


def generate_test_users(num_users=10):
    """Generate test users with random responses."""
    session = SessionLocal()
    
    # Create survey if not exists
    survey = session.query(Survey).filter_by(id=1).first()
    if not survey:
        survey = Survey(id=1, name="Тестовый опрос", description="Опрос цен")
        session.add(survey)
        session.commit()
    
    # Create questions if not exist
    for idx, scenario in enumerate(SCENARIOS):
        question = session.query(Question).filter_by(id=scenario['id'], survey_id=1).first()
        if not question:
            question = Question(
                id=scenario['id'],
                survey_id=1,
                text=f"Question {scenario['id']}",
                question_type='test',
                position=idx
            )
            session.add(question)
    session.commit()
    
    # Generate users
    base_user_id = 2000000000
    for i in range(num_users):
        user_id = base_user_id + i
        group = random.choice(['A', 'B'])
        
        # Create user
        user = session.query(User).filter_by(user_id=user_id).first()
        if not user:
            user = User(user_id=user_id)
            session.add(user)
            session.commit()
        
        print(f"Creating user {user_id} in group {group}...")
        
        # Generate responses for each question
        for scenario in SCENARIOS:
            # Random answer
            answer_value = random.choice(scenario['answers'])
            
            # Create Answer
            answer = Answer(answer_text=str(answer_value))
            session.add(answer)
            session.commit()
            session.refresh(answer)
            
            # Create Response
            now = datetime.now()
            response = Response(
                user_id=user_id,
                survey_id=1,
                question_id=scenario['id'],
                variant_group=GroupEnum[group],
                answer_id=answer.id,
                timestamp_start=now,
                timestamp_end=now,
                raw={'group': group, 'answer': str(answer_value)}
            )
            session.add(response)
        
        session.commit()
        print(f"  ✅ Created {len(SCENARIOS)} responses")
    
    session.close()
    print(f"\n✅ Generated {num_users} test users!")


if __name__ == "__main__":
    print("=" * 60)
    print("Generating Test Data")
    print("=" * 60)
    
    # Generate 20 test users (roughly 10 in each group)
    generate_test_users(num_users=20)
    
    # Show statistics
    from data_exporter import DataExporter
    exporter = DataExporter()
    stats = exporter.get_survey_statistics(survey_id=1)
    
    print("\n" + "=" * 60)
    print("Database Statistics:")
    print(f"  Total responses: {stats['total_responses']}")
    print(f"  Unique users: {stats['unique_users']}")
    print(f"  By group: {stats['group_counts']}")
    print("=" * 60)
