# Деплой Telegram бота на бесплатные хостинги

## 1. Railway.app (Рекомендуется!)

### Преимущества:
- ✅ 500 часов бесплатно в месяц
- ✅ Поддержка SQLite  
- ✅ Автодеплой из GitHub
- ✅ Простая настройка

### Инструкция:
1. Создайте аккаунт на [railway.app](https://railway.app)
2. Подключите GitHub аккаунт
3. Загрузите код проекта в GitHub репозиторий
4. В Railway: "New Project" → "Deploy from GitHub repo"
5. Выберите свой репозиторий
6. Добавьте переменную окружения: `TELEGRAM_BOT_TOKEN` = ваш токен
7. Deploy автоматически начнется!

---

## 2. Render.com

### Преимущества:
- ✅ Бесплатно (с лимитами)
- ✅ Поддержка SQLite
- ✅ Автодеплой из GitHub

### Инструкция:
1. Регистрация на [render.com](https://render.com)
2. "New" → "Web Service"
3. Подключить GitHub репозиторий
4. Настройки:
   - Environment: `Python 3`
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `python bot.py`
5. Environment Variables: `TELEGRAM_BOT_TOKEN` = ваш токен

---

## 3. Heroku (Платный, но есть пробный период)

### Инструкция:
1. Регистрация на [heroku.com](https://heroku.com)
2. Установить Heroku CLI
3. В папке проекта:
```bash
heroku login
heroku create ваш-бот-название
heroku config:set TELEGRAM_BOT_TOKEN=ваш_токен
git add .
git commit -m "Deploy bot"
git push heroku main
```

---

## 4. PythonAnywhere (Простой)

### Преимущества:
- ✅ Бесплатный план есть
- ✅ Простая настройка
- ✅ Веб-интерфейс

### Инструкция:
1. Регистрация на [pythonanywhere.com](https://pythonanywhere.com)
2. В Dashboard: "Tasks" → "Always-On Tasks" (платно) ИЛИ "Console"
3. Загрузить файлы через Files
4. В Console установить зависимости:
```bash
pip3.10 install --user -r requirements.txt
```
5. Создать задачу для запуска `python3.10 bot.py`

---

## 5. Replit (Очень простой)

### Преимущества:
- ✅ Совсем бесплатно
- ✅ Веб-IDE
- ✅ Не нужен Git

### Инструкция:
1. Зайти на [replit.com](https://replit.com)
2. "Create Repl" → "Import from GitHub" или загрузить файлы
3. Добавить в Secrets: `TELEGRAM_BOT_TOKEN` = ваш токен
4. Нажать "Run"

**Минус**: может засыпать через время, нужно включить "Always On" (платно)

---

## Быстрый старт для Railway:

1. **Создать GitHub репозиторий:**
   - Зарегистрируйтесь на GitHub
   - Создайте новый репозиторий
   - Загрузите все файлы проекта (кроме .env)

2. **Настройка проекта:**
   - Файлы уже готовы: `Procfile`, `requirements.txt`, `runtime.txt`
   - Убедитесь, что `.env` в `.gitignore`

3. **Деплой на Railway:**
   - Зарегистрируйтесь на railway.app
   - "New Project" → "Deploy from GitHub repo"
   - Выберите репозиторий
   - Variables → Add → `TELEGRAM_BOT_TOKEN` = ваш токен бота
   - Deploy!

4. **Проверка:**
   - Перейдите в "Deployments" - должен быть статус "Success"
   - Logs покажет "🤖 Бот для A/B тестирования запущен"

**Готово!** Бот будет работать 24/7 бесплатно в рамках лимита.

---

## Важные моменты:

1. **База данных**: SQLite файлы могут не сохраняться при перезапуске на некоторых платформах
2. **Переменные окружения**: Всегда добавляйте `TELEGRAM_BOT_TOKEN` в секретные переменные
3. **Логи**: Проверяйте логи для отладки
4. **Лимиты**: У бесплатных планов есть ограничения по времени работы

**Рекомендую Railway - самый простой и надежный для старта!**