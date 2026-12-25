import os
import logging
import discord
from discord.ext import commands
from dotenv import load_dotenv
import random
import asyncio
import re

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

load_dotenv()

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")

if not DISCORD_TOKEN:
    raise ValueError("Missing DISCORD_TOKEN in .env file")

intents = discord.Intents.default()
intents.message_content = True
intents.guilds = True
intents.members = True
intents.messages = True

bot = commands.Bot(command_prefix="!", intents=intents, help_command=None)

# Храним историю диалогов по каналам
chat_histories = {}
# Храним состояние игры "угадай число"
guess_games = {}
# Защита от спама
last_responses = {}
SPAM_THRESHOLD = 5  # макс. сообщений от бота в секунду
SPAM_CLEANUP_INTERVAL = 60  # очищать старые записи каждые 60 сек


def get_history(channel_id):
    """Получить или создать историю диалога для канала"""
    if channel_id not in chat_histories:
        chat_histories[channel_id] = [
            {
                "role": "system",
                "content": (
                    "You are a friendly, helpful AI assistant. "
                    "Keep your responses short and natural, like a real person chatting. "
                    "Use simple language, be polite, and engaging. "
                    "Respond in the same language as the user."
                )
            }
        ]
    return chat_histories[channel_id]


def split_message(text, max_length=2000):
    """Разбить длинное сообщение на несколько частей"""
    if len(text) <= max_length:
        return [text]
    
    parts = []
    while len(text) > max_length:
        # Ищем ближайший перенос строки
        split_pos = text.rfind("\n", 0, max_length)
        if split_pos == -1:
            split_pos = max_length
        
        parts.append(text[:split_pos].strip())
        text = text[split_pos:].strip()
    
    if text:
        parts.append(text)

    return parts


def get_smart_response(user_message):
    """Умные ответы без AI — анализируют сообщение и дают контекстный ответ"""
    user_message_lower = user_message.lower().strip()

    # Приветствия
    if any(word in user_message_lower for word in ["привет", "здравствуй", "хай", "hello", "hi", "доброе"]):
        return random.choice([
            "Привет! 👋 Как дела?",
            "Здравствуй! Рад тебя видеть! 😊",
            "Хай! Что нового? 🤩",
            "Приветик! Чем могу помочь? 😄",
            "Здравствуй! Отличное настроение сегодня! ✨",
        ])

    # Прощания
    if any(word in user_message_lower for word in ["пока", "до свидания", "бай", "bye", "прощай"]):
        return random.choice([
            "Пока! Заходи ещё! 👋😊",
            "До свидания! Хорошего дня! 🌟",
            "Бай! Было приятно пообщаться! 🤖💙",
            "До встречи! Удачи! 🍀",
        ])

    # Как дела
    if any(word in user_message_lower for word in ["как дела", "как ты", "как поживаешь", "what's up"]):
        return random.choice([
            "Отлично! Работаю и рад общению! 😊 А у тебя?",
            "Прекрасно! Готов помогать! 💪 А как твои дела?",
            "Замечательно! Спасибо что спрашиваешь! 🤖✨",
            "Супер! Всё работает! А ты как? 😄",
        ])

    # Спасибо
    if any(word in user_message_lower for word in ["спасибо", "благодарю", "thanks", "сенкс"]):
        return random.choice([
            "Пожалуйста! 😊 Обращайся!",
            "Не за что! Рад помочь! 💪",
            "Всегда пожалуйста! 🤗",
            "Всегда рад! 😊",
        ])

    # Кого зовут
    if any(word in user_message_lower for word in ["как тебя зовут", "твоё имя", "who are you"]):
        return "Я AI-бот! Могу пообщаться, рассказать шутку или факт. Попробуй !справка 😄"

    # Вопросы с "что"
    if user_message_lower.startswith("что ") or user_message_lower.startswith("что?"):
        return random.choice([
            f"Хм, интересный вопрос про «{user_message[:50]}»... Давай обсудим подробнее! 🤔",
            f"Это сложная тема! Расскажи, что ты уже знаешь? 📚",
            f"Отличный вопрос! Я думаю, что тут нужно больше контекста 😊",
        ])

    # Вопросы с "почему"
    if user_message_lower.startswith("почему ") or user_message_lower.startswith("почему?"):
        return random.choice([
            "Хороший вопрос! Давай разберёмся вместе 🤔",
            "Интересно! А что ты сам думаешь по этому поводу? 💭",
            "Это зависит от контекста! Расскажи подробнее 📖",
        ])

    # Вопросы с "как"
    if user_message_lower.startswith("как ") or user_message_lower.startswith("как?"):
        return random.choice([
            "Давай разберёмся! Расскажи подробнее, что именно тебя интересует? 🤔",
            "Хороший вопрос! Я постараюсь помочь 😊",
            "Зависит от ситуации! Расскажи больше контекста 📖",
        ])

    # Согласие/подтверждение
    if any(word in user_message_lower for word in ["да", "согласен", "верно", "точно", "правильно"]):
        return random.choice([
            "Рад, что мы согласны! 😊",
            "Отлично! 👍",
            "Супер! Что дальше? 🎉",
        ])

    # Несогласие
    if any(word in user_message_lower for word in ["нет", "не согласен", "неверно", "ошибка"]):
        return random.choice([
            "Понял! А как ты думаешь? 🤔",
            "Интересно! Расскажи свою точку зрения 💬",
            "Хорошо, давай обсудим! 📖",
        ])

    # Любые другие сообщения — контекстный ответ
    return random.choice([
        f"Интересно! Расскажи подробнее про «{user_message[:30]}»! 🤔",
        f"Хм, надо подумать... 😅 А что ты думаешь?",
        f"Понятно! А можешь рассказать подробнее? 🤖",
        f"Ого, спасибо что поделился! 😊",
        f"Звучит интересно! Продолжай! 👀",
        f"Я тебя понимаю! Что дальше? 💬",
        f"Ого! А что ты сам об этом думаешь? 🤔",
        f"Круто! Расскажи ещё! 😄",
        f"Хм, любопытно! 🧐",
        f"Понял тебя! 👍",
        f"Ага, понятно! А что дальше? 😊",
        f"Увлекательно! Продолжай! 📖",
        f"Согласен! Это интересно! 🤩",
        f"Вау, здорово! Расскажи ещё! 🎉",
    ])


@bot.event
async def on_ready():
    logger.info(f"Бот {bot.user} вошёл в систему!")
    logger.info(f"Участников: {len(bot.guilds)} серверов")
    logger.info("-" * 30)


@bot.event
async def on_message(message):
    # Игнорируем сообщения самого бота
    if message.author == bot.user:
        return

    # Логирование входящих сообщений
    logger.info(f"Сообщение от {message.author}: {message.content[:100]}")

    # Игнорируем пустые сообщения
    if not message.content or message.content.isspace():
        logger.info("Пропуск: пустое сообщение")
        return

    # Игнорируем системные embed сообщения
    if message.embeds and not message.content:
        logger.info("Пропуск: системное embed сообщение")
        return

    # Сначала обрабатываем команды
    await bot.process_commands(message)

    # Если это команда — выходим
    if message.content.startswith("!"):
        logger.info(f"Пропуск: команда {message.content[:50]}")
        return

    # Защита от спама с очисткой старых записей
    now = asyncio.get_event_loop().time()
    author_id = message.author.id
    
    # Очищаем старые записи о спаме (каждый раз с вероятностью 10%)
    if random.random() < 0.1:
        keys_to_remove = [k for k, v in last_responses.items() if now - v[0] >= SPAM_CLEANUP_INTERVAL]
        for k in keys_to_remove:
            del last_responses[k]
    
    last_responses[author_id] = last_responses.get(author_id, [])
    last_responses[author_id] = [t for t in last_responses[author_id] if now - t < 1.0]

    if len(last_responses[author_id]) >= SPAM_THRESHOLD:
        logger.warning(f"Пропуск: спам от {message.author}")
        return
    last_responses[author_id].append(now)

    # Обработка команды угадывания
    if author_id in guess_games:
        try:
            guess = int(message.content)
            secret = guess_games[author_id]
            if guess == secret:
                await message.channel.send("🎉 Поздравляю! Ты угадал!")
                del guess_games[author_id]
                return
            elif guess < secret:
                await message.channel.send("📈 Больше!")
            else:
                await message.channel.send("📉 Меньше!")
            return
        except ValueError:
            pass

    # Обычная обработка сообщений — умные ответы без AI
    channel_id = message.channel.id
    history = get_history(channel_id)
    history.append({"role": "user", "content": message.content})

    # Ограничиваем историю
    if len(history) > 20:
        chat_histories[channel_id] = history[-18:]
        history = chat_histories[channel_id]

    # Генерируем умный ответ
    logger.info(f"Генерируем ответ для канала {channel_id}")
    ai_reply = get_smart_response(message.content)
    logger.info(f"Ответ сгенерирован: {ai_reply[:50]}...")

    history.append({"role": "assistant", "content": ai_reply})
    chat_histories[channel_id] = history

    # Отправляем ответ
    try:
        await message.channel.send(ai_reply, reference=message)
        logger.info("Ответ отправлен")
    except Exception as e:
        logger.error(f"Ошибка отправки ответа: {e}")


# ===== ОБЩИЕ КОМАНДЫ =====

@bot.command(name="clear")
async def clear_history(ctx):
    """Очистить историю диалога"""
    if ctx.channel.id in chat_histories:
        del chat_histories[ctx.channel.id]
        await ctx.reply("История диалога очищена.")
    else:
        await ctx.reply("История уже пуста.")


@bot.command(name="справка")
async def help_command(ctx):
    """Показать справку по командам"""
    embed = discord.Embed(
        title="🤖 Справка",
        description="Вот что я умею:",
        color=discord.Color.blue()
    )
    embed.add_field(name="!clear", value="Очистить историю диалога", inline=False)
    embed.add_field(name="!справка", value="Показать эту справку", inline=False)
    embed.add_field(name="!кто_я", value="Узнать информацию о тебе", inline=False)
    embed.add_field(name="!пошутить", value="Рассказать шутку", inline=False)
    embed.add_field(name="!факт", value="Рассказать случайный факт", inline=False)
    embed.add_field(name="!подбросить", value="Подбросить монетку", inline=False)
    embed.add_field(name="!кубик", value="Бросить кубик (1-6)", inline=False)
    embed.add_field(name="!случайное", value="Случайное число от 1 до 100", inline=False)
    embed.add_field(name="!погладить", value="Погладить бота", inline=False)
    embed.add_field(name="!обнять", value="Обнять бота", inline=False)
    embed.set_footer(text="Просто пиши мне — я отвечу как человек!")
    await ctx.reply(embed=embed)


# ===== УТИЛИТЫ =====

@bot.command(name="кто_я")
async def whoami(ctx):
    """Узнать информацию о пользователе"""
    user = ctx.author
    embed = discord.Embed(
        title=f"👤 Информация о {user.display_name}",
        color=discord.Color.purple()
    )
    embed.add_field(name="Имя", value=user.name, inline=True)
    embed.add_field(name="ID", value=user.id, inline=True)
    embed.add_field(name="Ник на сервере", value=user.display_name, inline=True)
    embed.add_field(
        name="Дата регистрации Discord",
        value=user.created_at.strftime("%d.%m.%Y"),
        inline=True
    )
    embed.set_footer(text=f"Запрос от {ctx.author}")
    await ctx.reply(embed=embed)


@bot.command(name="пошутить")
async def joke(ctx):
    """Рассказать шутку"""
    jokes = [
        "— Почему программисты путают Хэллоуин и Рождество?\n— Потому что Oct 31 = Dec 25 🎃🎄",
        "— Что сказал Wi-Fi роутер другому Wi-Fi роутеру?\n— Мы так давно вместе, что даже каналы не меняем 😄",
        "— Почему Python программисты носят очки?\n— Потому что они не могут C# 🤓",
        "— Сколько программистов нужно, чтобы вкрутить лампочку?\n— Ни одного, это аппаратная проблема 😂",
        "— Что общего у моего кода и моей жизни?\n— Нигде нет комментариев 🤷",
        "— Почему Java-программисты носят очки?\n— Потому что они не могут C#!",
        "— Я не ленивый, я на энергосберегающем режиме 🔋",
        "— Мой код работает только наполовину... зато половину я не вижу 🙈",
    ]
    await ctx.reply(random.choice(jokes))


@bot.command(name="факт")
async def fact(ctx):
    """Рассказать случайный факт"""
    facts = [
        "🐙 У осьминога три сердца и голубая кровь.",
        "🍯 Мёд — единственный продукт, который никогда не портится. Археологи находили съедобный мёд в гробницах фараонов!",
        "🦈 Акулы существуют дольше, чем деревья. Акулам ~400 млн лет, деревьям ~350 млн.",
        "🌕 На Луне есть деревья... из мрамора. Они установлены рядом с Обсерваторией Лик в Калифорнии.",
        "🐋 Сердце синего кита настолько большое, что маленький ребёнок мог бы проплыть через его артерию.",
        "🧠 Человеческий мозг потребляет 20% всей энергии тела, хотя составляет всего 2% массы.",
        "🐦 Колибри — единственная птица, которая может летать задом наперёд.",
        "🌍 На Земле больше деревьев, чем звёзд в Млечном Пути. Деревьев ~3 трлн, звёзд ~200-400 млрд.",
        "🐬 Дельфины спят с одним открытым глазом.",
        "🎵 Моцарт начал сочинять музыку в 5 лет.",
    ]
    await ctx.reply(random.choice(facts))


@bot.command(name="подбросить")
async def coinflip(ctx):
    """Подбросить монетку"""
    result = random.choice(["🪙 Орёл", "🪙 Решка"])
    await ctx.reply(result)


@bot.command(name="кубик")
async def dice(ctx):
    """Бросить кубик"""
    result = random.randint(1, 6)
    faces = {1: "⚀", 2: "⚁", 3: "⚂", 4: "⚃", 5: "⚄", 6: "⚅"}
    await ctx.reply(f"{faces[result]} Выпало: {result}")


@bot.command(name="случайное")
async def random_number(ctx):
    """Случайное число от 1 до 100"""
    result = random.randint(1, 100)
    await ctx.reply(f"🎲 Случайное число: **{result}**")


# ===== МИНИ-ИГРЫ =====

@bot.command(name="угадай")
async def guess_number(ctx):
    """Игра: угадай число от 1 до 100"""
    number = random.randint(1, 100)
    guess_games[ctx.author.id] = number
    await ctx.reply("🎲 Я загадал число от 1 до 100. Попробуй угадать! У тебя 7 попыток. 🎯")


# ===== ЭМОЦИИ =====

@bot.command(name="погладить")
async def pet(ctx):
    """Погладить бота"""
    responses = [
        f"{ctx.author.mention} погладил меня! *мур-мур* 🐱💕",
        f"{ctx.author.mention} погладил бота! *виляет хвостом* 🐶❤️",
        f"{ctx.author.mention} ласково погладил меня! *краснею* 😊💖",
        f"{ctx.author.mention} погладил! *счастливое жужжание* 🤖💞",
    ]
    await ctx.reply(random.choice(responses))


@bot.command(name="обнять")
async def hug(ctx):
    """Обнять бота"""
    responses = [
        f"{ctx.author.mention} обнял меня! *крепко-крепко* 🤗💝",
        f"{ctx.author.mention} обнял бота! *не хочу отпускать* 🫂❤️",
        f"{ctx.author.mention} обнял! *чувствую тепло* 🥰💕",
        f"{ctx.author.mention} обнял меня! *это лучшее что случалось* 🤖💖",
    ]
    await ctx.reply(random.choice(responses))


@bot.command(name="поцеловать")
async def kiss(ctx):
    """Поцеловать бота"""
    responses = [
        f"{ctx.author.mention} поцеловал меня! *система перегревается* 🔥😳",
        f"{ctx.author.mention} поцеловал бота! *баг: не могу говорить от счастья* 💋💘",
        f"{ctx.author.mention} поцеловал! *404: сердце не найдено* 💖😍",
    ]
    await ctx.reply(random.choice(responses))


@bot.command(name="пока")
async def goodbye(ctx):
    """Попрощаться"""
    responses = [
        f"Пока, {ctx.author.display_name}! 👋 До встречи!",
        f"Увидимся, {ctx.author.display_name}! 😊 Хорошего дня!",
        f"Прощай, {ctx.author.display_name}! Заходи ещё! 🤖💙",
    ]
    await ctx.reply(random.choice(responses))


if __name__ == "__main__":
    bot.run(DISCORD_TOKEN)
