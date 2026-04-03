import os
import logging

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters

from agent import process_message, reset_conversation

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def start(update: Update, context):
    await update.message.reply_text(
        "*Invoice Bot (AI Agent)*\n\n"
        "Just tell me what you need in plain English, e.g.:\n"
        '- "Send an invoice to Holy Cross for March Masses, 1 unit at £240"\n'
        '- "Add a new client called St Mary\'s"\n'
        '- "List my clients"\n\n'
        "/reset — Clear conversation history\n"
        "/start — Show this help message",
        parse_mode="Markdown",
    )


async def reset(update: Update, context):
    reset_conversation(update.effective_chat.id)
    await update.message.reply_text("Conversation cleared. What would you like to do?")


async def handle_message(update: Update, context):
    chat_id = update.effective_chat.id
    text = update.message.text

    try:
        agent_responses = await process_message(chat_id, text)

        for resp in agent_responses:
            if resp.file_path:
                with open(resp.file_path, "rb") as f:
                    await context.bot.send_document(
                        chat_id=chat_id,
                        document=f,
                        filename=os.path.basename(resp.file_path),
                        caption=resp.file_caption or "",
                    )
            if resp.text:
                await update.message.reply_text(resp.text, parse_mode="Markdown")

    except Exception as e:
        logger.error(f"Error processing message: {e}")
        await update.message.reply_text(f"Something went wrong: {e}")


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN not set in .env")

    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Bot started (AI Agent mode)")
    app.run_polling()


if __name__ == "__main__":
    main()
