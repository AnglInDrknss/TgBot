"""Telegram бот для проведения A/B тестирования опросов."""
import telebot
from telebot import types
from datetime import datetime
import time
import os
import traceback
from dotenv import load_dotenv
import random
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from db_models import Answer, User, GroupEnum, Base, Survey, Question, Response

# Загрузка переменных окружения
load_dotenv()
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./survey_bot.db")

if not TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN not set in .env or environment")

# Инициализация базы данных
engine = create_engine(DATABASE_URL, echo=False)
Base.metadata.create_all(engine)
SessionLocal = sessionmaker(bind=engine)

# Инициализация бота
bot = telebot.TeleBot(TOKEN, parse_mode=None)

# Состояние пользователей: {user_id: {'group': 'A'/'B', 'scenario_idx': int, 'results': []}}
user_states: dict = {}


def get_user_group(telegram_id: int):
    """Получить группу пользователя из БД или None, если пользователя нет."""
    session = SessionLocal()
    try:
        user = session.query(User).filter_by(user_id=telegram_id).first()
        if user and user.variant_group:
            return user.variant_group.value  # Возвращаем 'A' или 'B'
        return None
    finally:
        session.close()


def save_user_group(telegram_id: int, group: str):
    """Сохранить пользователя с группой в базу данных."""
    session = SessionLocal()
    try:
        user = session.query(User).filter_by(user_id=telegram_id).first()
        if not user:
            user = User(user_id=telegram_id, variant_group=GroupEnum[group])
            session.add(user)
            try:
                session.commit()
                print(f"✅ Создан новый пользователь: {telegram_id} в группе {group}")
            except Exception as commit_error:
                # Обработка ошибки дублирования (race condition)
                session.rollback()
                # Повторно загружаем пользователя после отката
                user = session.query(User).filter_by(user_id=telegram_id).first()
                if user:
                    print(f"ℹ️ Пользователь {telegram_id} уже существует в группе {user.variant_group.value if user.variant_group else 'не назначена'}")
                else:
                    # Если всё ещё не найден, пробрасываем ошибку
                    raise commit_error
        else:
            # Если группа не была установлена, устанавливаем её
            if not user.variant_group:
                user.variant_group = GroupEnum[group]
                session.commit()
                print(f"✅ Установлена группа {group} для пользователя {telegram_id}")
            else:
                print(f"ℹ️ Пользователь {telegram_id} уже в группе {user.variant_group.value}")
    except Exception as e:
        session.rollback()
        print(f"❌ Ошибка сохранения пользователя: {e}")
        traceback.print_exc()
    finally:
        session.close()



SCENARIOS = [
    {
        "id": 1,
        "text": "Как вы оцениваете свою готовность к запуску собственного бизнес-проекта (1–10)?",
        "group": "all"
    },
    {
        "id": 2,
        "text": "Какой график работы вам больше подходит? (1 – полностью удалённая, 10 – полностью офисная)?",
        "group": "all"
    },
    {
        "id": 3,
        "text": {
            "A": "Наш алгоритм предсказывает, что 70% ваших сделок будут прибыльными. Вы начнете работу? ",
            "B": "Наш алгоритм предсказывает, что 30% ваших сделок будут убыточными. Вы начнете работу? "
        },
        "group": "split"
    },
    {
        "id": 4,
        "text": {
            "A": "Вы бы выбрали сервис, который позволяет сохранить 80% вашего дохода после налогов? ",
            "B": "Вы бы выбрали сервис, который забирает 20% вашего дохода в виде налогов и сборов? "
        },
        "group": "split"
    },
    {
        "id": 5,
        "text": {
            "A": "Вам начислили 2000 бонусов. Вы можете забрать 1000 сейчас или рискнуть всеми бонусами, имея шанс (50/50) получить всю сумму. Рискнете?",
            "B": "Вам начислили 2000 бонусов. Вы можете потерять 1000 сейчас или рискнуть (50/50) и не потерять ничего. Рискнете?"
        },
        "group": "split"
    },
    {
        "id": 6,
        "text": "Используете ли вы нейросети для автоматизации рутинных задач? ",
        "group": "all"
    },
    {
        "id": 7,
        "text": "Важен ли для вас минималистичный дизайн в бизнес-приложениях? ",
        "group": "all"
    },
    {
        "id": 8,
        "text": "Готовы ли вы делегировать принятие мелких решений искусственному интеллекту? ",
        "group": "all"
    },
    {
        "id": 9,
        "text": {
            "A": "Подписка на аналоги стоит 15 000 руб/мес. Сколько вы готовы платить за наш сервис? ",
            "B": "Подписка на аналоги стоит 500 руб/мес. Сколько вы готовы платить за наш сервис? "
        },
        "group": "split"
    },
    {
        "id": 10,
        "text": {
            "A": "Вы наймете ассистента, если его эффективность составляет 90% от нормы? ",
            "B": "Вы наймете ассистента, если его процент ошибок составляет 10% от нормы? "
        },
        "group": "split"
    },
    {
        "id": 11,
        "text": {
            "A": "Вы вложили 50 000 в проект. Он не растет. Вы выйдете сейчас, сохранив 25 000, или подождете (шанс 50/50 потерять все или вернуть)? * ",
            "B": "Вы вложили 50 000. Проект в минусе на 25 000. Вы закроете его сейчас или рискнете (50/50 выйти в ноль или потерять всё)? "
        },
        "group": "split"
    },
    {
        "id": 12,
        "text": "Как часто вы анализируете свои расходы за месяц? (1 – никогда, 10 – всегда)?",
        "group": "all"
    },
    {
        "id": 13,
        "text": "Считаете ли вы, что интуиция в бизнесе важнее, чем сухие цифры?",
        "group": "all"
    },
    {
        "id": 14,
        "text": {
            "A": "В среднем настройка профиля занимает 60 минут. Сколько времени вы готовы потратить?",
            "B": "В среднем настройка профиля занимает 5 минут. Сколько времени вы готовы потратить?" 
        },
        "group": "split"
    },
    {
        "id": 15,
        "text": {
            "A": "Рекламная кампания привлечет 400 новых клиентов. Запустили ли бы вы её?",
            "B": "Рекламная кампания оставит 600 человек неохваченными из 1000. Запустили ли бы вы её?"
        },
        "group": "split"
    },
    {
        "id": 16,
        "text": {
            "A": "Вы получили грант 10 000. Вы можете вложить 5 000 в надежный актив или рискнуть всеми 10 000 (50/50 удвоить или потерять все).",
            "B": "Вы получили грант 10 000. Вы можете потерять 5 000 гарантированно или рискнуть всеми 10 000 (50/50 потерять всё или сохранить)."
        },
        "group": "split"
    },
    {
        "id": 17,
        "text": "Какой мессенджер вы считаете наиболее безопасным для деловой переписки?",
        "group": "all"
    },
    {
        "id": 18,
        "text": "Планируете ли вы проходить курсы повышения квалификации в ближайшие полгода?",
        "group": "all"
    },
    {
        "id": 19,
        "text": {
            "A": "Средняя зарплата в этой нише — 200 000 руб. Какую сумму вы предложите кандидату?",
            "B": "Средняя зарплата в этой нише — 40 000 руб. Какую сумму вы предложите кандидату?" 
        },
        "group": "split"
    },
    {
        "id": 20,
        "text": {
            "A": "Наш софт работает без сбоев 95% времени. Считаете ли вы это надежным?",
            "B": "Наш софт дает сбои в 5% случаев. Считаете ли вы это критичным?"
        },
        "group": "split"
    },
    {
        "id": 21,
        "text": {
            "A": "У вас есть купон на 500 руб. Вы примените его сейчас или рискнете (50/50) получить купон на 1000 руб?",
            "B": "У вас есть купон на 1000 руб. Вы отдадите 500 руб сейчас или рискнете (50/50) потерять весь купон?"
        },
        "group": "split"
    },
    {
        "id": 22,
        "text": {
            "A": "Банк одобрил кредит под 12% годовых. Считаете ли вы это выгодным предложением?",
            "B": "Банк требует переплату в 1% в месяц. Считаете ли вы это выгодным предложением?"
        },
        "group": "split"
    },
    {
        "id": 23,
        "text": {
            "A": "8 из 10 пользователей довольны сервисом. Вы бы рекомендовали его?",
            "B": "2 из 10 пользователей недовольны сервисом. Вы бы рекомендовали его?"
        },
        "group": "split"
    },
    {
        "id": 24,
        "text": "Контрольный вопрос: Для подтверждения корректности данных выберите вариант «Синий» в списке ниже.",
        "group": "all"
    },

]

# Список вопросов с вариантами ответа Да/Нет (ID вопросов)
other_questions = [3, 4, 5, 6, 7, 8, 10, 11, 13, 15, 18, 20, 22, 23]


def save_answer_to_state(state: dict, scenario: dict, user_answer: str) -> None:
    """Сохранить ответ пользователя во временное хранилище с временными метками."""
    timestamp_end = time.time()
    timestamp_start = state['start_time']
    
    result = {
        "scenario_id": scenario['id'],
        "user_answer": user_answer,
        "timestamp_start": timestamp_start,
        "timestamp_end": timestamp_end,
        "time": timestamp_end - timestamp_start
    }
    state['results'].append(result)
    state['scenario_idx'] += 1


def ensure_survey_exists(session, survey_id: int = 1) -> Survey:
    """Проверить существование опроса, создать если его нет."""
    survey = session.query(Survey).filter_by(id=survey_id).first()
    if not survey:
        survey = Survey(
            id=survey_id,
            name="A/B тестирование",
            description="Опрос потребительских предпочтений"
        )
        session.add(survey)
        session.commit()
    return survey


def ensure_questions_exist(session, scenarios: list, survey_id: int = 1) -> None:
    """Проверить существование вопросов, создать отсутствующие."""
    for idx, scenario in enumerate(scenarios):
        question = session.query(Question).filter_by(
            id=scenario['id'],
            survey_id=survey_id
        ).first()
        
        if not question:
            # Для A/B вопросов сохраняем текст варианта A
            if isinstance(scenario['text'], dict):
                text = scenario['text'].get('A') or list(scenario['text'].values())[0]
            else:
                text = scenario['text']
            
            question = Question(
                id=scenario['id'],
                survey_id=survey_id,
                text=text,
                question_type='survey',
                position=idx
            )
            session.add(question)
    session.commit()


def random_group(user_id):
    """Создать пользователя со случайной группой, если его нет. Возвращает группу пользователя."""
    user_group = get_user_group(user_id)
    if not user_group:
        # Подсчитываем пользователей в каждой группе для балансировки
        session = SessionLocal()
        try:
            count_a = session.query(User).filter_by(variant_group=GroupEnum.A).count()
            count_b = session.query(User).filter_by(variant_group=GroupEnum.B).count()
            
            # Назначаем в группу с меньшим количеством пользователей
            if count_a <= count_b:
                group = 'A'
            else:
                group = 'B'
        finally:
            session.close()
        
        save_user_group(user_id, group)
        return group
    return user_group

@bot.message_handler(commands=['start'])
def start_message(message):
    """Обработчик команды /start - приветствие."""
    user_id = message.from_user.id
    
    print(f"🟢 Команда /start от пользователя: {user_id}")

    # Создаем пользователя, если его нет (функция сама проверит)
    random_group(user_id)

    welcome_text = (
        "Привет! Мы — команда студентов, помогаем одному стартапу запустить новую линейку продуктов. \n"
        "Нам очень важно узнать мнение нашей аудитории. \n"
        "Можешь уделить 5 минут и ответить на несколько вопросов о потребительских предпочтениях? \n"
        "Это не займет много времени и очень нам поможет! Начинай опрос с /test!"
    )
    bot.send_message(message.chat.id, welcome_text)

@bot.message_handler(commands=['test'])
def start_test(message):
    """Обработчик команды /test - начало опроса."""
    user_id = message.from_user.id

    # Создаем пользователя, если его нет, или получаем существующую группу
    group = random_group(user_id)

    # Инициализируем состояние опроса для пользователя
    user_states[user_id] = {
        'group': group,
        'scenario_idx': 0,
        'results': []
    }

    print(f"📋 Пользователь {user_id} начал опрос (группа {group})")
    send_scenario(message.chat.id, user_id)

def send_scenario(chat_id, user_id):
    """Отправить текущий вопрос пользователю."""
    state = user_states[user_id]
    idx = state['scenario_idx']
    
    # Проверяем, закончились ли вопросы
    if idx >= len(SCENARIOS):
        finish_test(chat_id, user_id)
        return

    scenario = SCENARIOS[idx]
    
    # Выбираем текст вопроса в зависимости от группы (A/B тестирование)
    if scenario.get('group') == 'split':
        text = scenario['text'][state['group']]
    else:
        text = scenario['text']
    
    msg_text = f"Вопрос {idx + 1}/{len(SCENARIOS)}:\n\n{text}\n\n"
    state['start_time'] = time.time()  # Засекаем время начала ответа
    
    # Контрольный вопрос с выбором цвета
    if scenario['id'] == 24:
        options = ["Красный", "Зеленый", "Синий", "Желтый"]
        keyboard = types.InlineKeyboardMarkup()
        for opt in options:
            button = types.InlineKeyboardButton(opt, callback_data=opt)
            keyboard.add(button)
        bot.send_message(chat_id, msg_text, reply_markup=keyboard)
        return
    
    # Вопросы с вариантами Да/Нет
    if scenario['id'] in other_questions:
        keyboard = types.InlineKeyboardMarkup()
        buttonYes = types.InlineKeyboardButton("Да", callback_data="yes")
        buttonNo = types.InlineKeyboardButton("Нет", callback_data="no")
        keyboard.add(buttonYes, buttonNo)
        bot.send_message(chat_id, msg_text, reply_markup=keyboard)
        return
    
    # Вопросы с текстовым/числовым ответом
    msg = bot.send_message(chat_id, msg_text)
    bot.register_next_step_handler(msg, process_scenario_answer, user_id)
def process_scenario_answer(message, user_id):
    """Обработка текстового/числового ответа пользователя."""
    chat_id = message.chat.id
    state = user_states.get(user_id)
    if not state:
        bot.send_message(chat_id, "Произошла ошибка. Начни заново с /test")
        return
    
    user_answer = message.text.strip()
    scenario = SCENARIOS[state['scenario_idx']]
    
    # Валидация ответа в зависимости от типа вопроса
    if scenario['id'] in [1, 2, 12]:  # Вопросы со шкалой 1-10
        if not user_answer.isdigit() or not (1 <= int(user_answer) <= 10):
            msg = bot.send_message(chat_id, "⚠️ Пожалуйста, введите число от 1 до 10.")
            bot.register_next_step_handler(msg, process_scenario_answer, user_id)
            return
    elif not user_answer:
        msg = bot.send_message(chat_id, "⚠️ Пожалуйста, введите ответ.")
        bot.register_next_step_handler(msg, process_scenario_answer, user_id)
        return
    
    # Сохраняем ответ
    save_answer_to_state(state, scenario, str(user_answer))
    send_scenario(chat_id, user_id)


def process_callback_answer(call):
    """Общая обработка callback-ответов (кнопки)."""
    user_id = call.from_user.id
    chat_id = call.message.chat.id
    state = user_states.get(user_id)
    
    if not state:
        bot.answer_callback_query(call.id, "Ошибка состояния. Начните с /test")
        return
    
    bot.answer_callback_query(call.id)
    
    # Сохраняем ответ
    scenario = SCENARIOS[state['scenario_idx']]
    save_answer_to_state(state, scenario, call.data)
    send_scenario(chat_id, user_id)


@bot.callback_query_handler(func=lambda call: call.data in ["yes", "no"])
def callback_other(call):
    """Обработка ответов на вопросы типа Да/Нет."""
    process_callback_answer(call)


@bot.callback_query_handler(func=lambda call: call.data in ["Красный", "Зеленый", "Синий", "Желтый"])
def callback_control_question(call):
    """Обработка контрольного вопроса (выбор цвета)."""
    process_callback_answer(call)


def finish_test(chat_id, user_id):
    """Завершение опроса и сохранение результатов в БД."""
    state = user_states.get(user_id)
    
    if not state:
        bot.send_message(chat_id, "❌ Ошибка: состояние опроса не найдено")
        print(f"❌ Состояние не найдено для пользователя {user_id}")
        return
    
    print(f"📝 Завершение опроса для пользователя {user_id}")
    print(f"   Получено ответов: {len(state['results'])}")
    
    try:
        session = SessionLocal()
        
        # Шаг 1: Проверка существования опроса и вопросов
        ensure_survey_exists(session, survey_id=1)
        ensure_questions_exist(session, SCENARIOS, survey_id=1)
        
        # Шаг 2: Сохранение ответов (Responses)
        print(f"  Сохранение {len(state['results'])} ответов...")
        for res in state['results']:
            # Сохраняем текст ответа
            answer_text = str(res['user_answer']) if res['user_answer'] is not None else ''
            answer = Answer(answer_text=answer_text)
            session.add(answer)
            session.commit()
            session.refresh(answer)
            
            # Сохраняем связь ответа с вопросом и пользователем
            response = Response(
                user_id=user_id,
                survey_id=1,
                question_id=res['scenario_id'],
                variant_group=GroupEnum[state['group']],  # A или B
                answer_id=answer.id,
                timestamp_start=datetime.fromtimestamp(res['timestamp_start']),
                timestamp_end=datetime.fromtimestamp(res['timestamp_end']),
                raw={
                    'timestamp_start': res['timestamp_start'],
                    'timestamp_end': res['timestamp_end'],
                    'group': state['group'],
                    'answer': answer_text
                }
            )
            session.add(response)
        
        session.commit()
        print(f"✅ Сохранено {len(state['results'])} ответов для пользователя {user_id}")
        session.close()
        
    except Exception as e:
        print(f"❌ Ошибка при сохранении: {e}")
        traceback.print_exc()
    
    # Отправляем сообщение об успешном завершении
    bot.send_message(chat_id, "✅ Опрос завершен! Спасибо за помощь в исследовании.")
    
    # Очищаем состояние пользователя
    if user_id in user_states:
        del user_states[user_id]


if __name__ == "__main__":
    print("="*60)
    print("🤖 Бот для A/B тестирования запущен")
    print("="*60)
    bot.infinity_polling()

