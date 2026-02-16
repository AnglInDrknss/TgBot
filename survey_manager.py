"""Survey management logic for the telegram bot."""
from sqlalchemy.orm import sessionmaker
from db_models import Survey, Question, Response
from typing import Optional, Dict, List

class SurveyManager:
    """Manages survey operations: creation, questions, responses."""
    
    def __init__(self, engine):
        self.SessionLocal = sessionmaker(bind=engine)
    
    def create_survey(self, name: str, description: str = None) -> Survey:
        """Create a new survey."""
        session = self.SessionLocal()
        try:
            survey = Survey(name=name, description=description)
            session.add(survey)
            session.commit()
            survey_id = survey.id
            session.refresh(survey)
            return survey
        finally:
            session.close()
    
    def add_question(self, survey_id: int, text: str, question_type: str = "text", 
                    meta: Dict = None, position: int = None) -> Question:
        """Add a question to a survey."""
        session = self.SessionLocal()
        try:
            # Get max position if not provided
            if position is None:
                max_pos = session.query(Question).filter_by(survey_id=survey_id).count()
                position = max_pos
            
            question = Question(
                survey_id=survey_id,
                text=text,
                question_type=question_type,
                meta=meta,
                position=position
            )
            session.add(question)
            session.commit()
            session.refresh(question)
            return question
        finally:
            session.close()
    
    def get_survey(self, survey_id: int) -> Optional[Survey]:
        """Get survey by ID."""
        session = self.SessionLocal()
        try:
            return session.query(Survey).filter_by(id=survey_id).first()
        finally:
            session.close()
    
    def get_questions(self, survey_id: int) -> List[Question]:
        """Get all questions for a survey, ordered by position."""
        session = self.SessionLocal()
        try:
            questions = session.query(Question).filter_by(survey_id=survey_id).order_by(Question.position).all()
            # Convert to list to detach from session
            result = []
            for q in questions:
                session.expunge(q)
                result.append(q)
            return result
        finally:
            session.close()
    
    def save_response(self, user_id: int, survey_id: int, question_id: int, answer: str) -> Response:
        """Save user's response to a question."""
        session = self.SessionLocal()
        try:
            response = Response(
                user_id=user_id,
                survey_id=survey_id,
                question_id=question_id,
                answer=answer
            )
            session.add(response)
            session.commit()
            session.refresh(response)
            print(f"✅ Response saved - User: {user_id}, Q: {question_id}, Answer: {answer}")
            return response
        except Exception as e:
            session.rollback()
            print(f"❌ Error saving response: {e}")
            return None
        finally:
            session.close()
    
    def get_user_responses(self, user_id: int, survey_id: int) -> List[Response]:
        """Get all responses from user for a survey."""
        session = self.SessionLocal()
        try:
            responses = session.query(Response).filter_by(
                user_id=user_id,
                survey_id=survey_id
            ).all()
            result = []
            for r in responses:
                session.expunge(r)
                result.append(r)
            return result
        finally:
            session.close()


# Example survey setup
def setup_example_survey(survey_manager: SurveyManager):
    """Create example survey with questions."""
    survey = survey_manager.create_survey(
        name="Социальное исследование",
        description="Тест для изучения принятия решений"
    )
    
    # Добавляем вопросы
    questions = [
        ("Вам предлагают 100 рублей гарантировано. Вы согласны?", "yes_no"),
        ("А если есть 50% шанс получить 200 рублей, 50% - ничего?", "yes_no"),
        ("Какой вариант вам больше нравится?", "single_choice"),
    ]
    
    for i, (text, qtype) in enumerate(questions):
        survey_manager.add_question(
            survey.id,
            text=text,
            question_type=qtype,
            position=i
        )
    
    return survey
