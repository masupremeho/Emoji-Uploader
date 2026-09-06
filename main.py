import os
import json
import threading
import asyncio
import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv('DISCORD_TOKEN')
MASTER_ADMIN = int(os.getenv('MASTER_ADMIN_ID', 705721612942704650))

def get_admins():
    try:
        with open('admins.json', 'r') as f:
            return json.load(f).get("admins", [MASTER_ADMIN])
    except FileNotFoundError:
        return [MASTER_ADMIN]

def is_authorized():
    async def predicate(ctx):
        return ctx.author.id in get_admins() or ctx.author.id == MASTER_ADMIN
    return commands.check(predicate)

def get_prefix(bot, message):
    saved_prefix = '`'
    if message.guild:
        try:
            with open('prefixes.json', 'r') as f:
                saved_prefix = json.load(f).get(str(message.guild.id), '`')
        except FileNotFoundError:
            pass
            
    return commands.when_mentioned_or(saved_prefix)(bot, message)

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix=get_prefix, intents=intents, help_command=None)

def terminal_loop(loop):
    print("💻 Terminal active! Commands: stop, status")
    while True:
        try:
            cmd = input().strip().lower()
            if cmd == 'stop':
                print("🛑 Shutting down...")
                asyncio.run_coroutine_threadsafe(bot.close(), loop)
                break
            elif cmd == 'status':
                print(f"📊 Online in {len(bot.guilds)} servers.")
        except (EOFError, KeyboardInterrupt):
            break

@bot.command()
@is_authorized()
async def reload(ctx):
    try:
        await bot.reload_extension('cogs.emoji_manager')
        await ctx.send("✅ Reload complete. Changes are now active.")
    except Exception as e:
        await ctx.send(f"❌ Reload failed: `{e}`")

@bot.event
async def setup_hook():
    await bot.load_extension('cogs.emoji_manager')

@bot.event
async def on_ready():
    print(f"✅ Bot online as {bot.user}")
    os.makedirs("local_emojis", exist_ok=True)
    if not getattr(bot, '_terminal_started', False):
        bot._terminal_started = True
        threading.Thread(target=terminal_loop, args=(bot.loop,), daemon=True).start()

if __name__ == "__main__":
    if not TOKEN:
        raise ValueError("Missing DISCORD_TOKEN in .env file.")
    bot.run(TOKEN)