import discord
from discord.ext import commands
import json, threading, asyncio, os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# --- SECURITY ENGINE ---
TOKEN = os.getenv("DISCORD_TOKEN")
MASTER_ADMIN = int(os.getenv("MASTER_ADMIN_ID")) if os.getenv("MASTER_ADMIN_ID") else None
ADMIN_IDS = [int(item.strip()) for item in os.getenv("ADMIN_IDS", "").split(",") if item.strip().isdigit()]

if not TOKEN:
    raise SystemExit("Missing DISCORD_TOKEN. Set DISCORD_TOKEN in your environment before running the bot.")

if not MASTER_ADMIN:
    raise SystemExit("Missing MASTER_ADMIN_ID. Set MASTER_ADMIN_ID in your environment before running the bot.")


def get_admins():
    admins = set(ADMIN_IDS)
    admins.add(MASTER_ADMIN)
    try:
        with open("admins.json", "r") as f:
            admins.update(json.load(f).get("admins", []))
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return list(admins)

def is_authorized():
    async def predicate(ctx):
        return ctx.author.id in get_admins() or ctx.author.id == MASTER_ADMIN
    return commands.check(predicate)
# -----------------------

# 1. Dynamic Prefix & Mention Loader
def get_prefix(bot, message):
    saved_prefix = '`' # Default
    if message.guild:
        try:
            with open('prefixes.json', 'r') as f:
                saved_prefix = json.load(f).get(str(message.guild.id), '`')
        except FileNotFoundError:
            pass
            
    # Allow the bot to respond to either the configured prefix or a mention.
    return commands.when_mentioned_or(saved_prefix)(bot, message)

# 2. Required Intents (To read messages)
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix=get_prefix, intents=intents, help_command=None)

# 4. Background Terminal (Doesn't freeze Discord)
def terminal_loop(loop):
    print("💻 Terminal active! Commands: stop, status")
    while True:
        cmd = input().strip().lower()
        if cmd == 'stop':
            print("🛑 Shutting down...")
            asyncio.run_coroutine_threadsafe(bot.close(), loop)
            break
        elif cmd == 'status':
            print(f"📊 Online in {len(bot.guilds)} servers.")

# 5. Hot-Reload Command
@bot.command()
@is_authorized()
async def reload(ctx):
    """Updates your code without turning the bot off!"""
    try:
        await bot.reload_extension('cogs.emoji_manager')
        await ctx.send("Reload complete. The latest changes are now active.")
    except Exception as e:
        await ctx.send(f"❌ Reload failed: {e}")

# 6. Startup Routine
@bot.event
async def setup_hook():
    await bot.load_extension('cogs.emoji_manager')

@bot.event
async def on_ready():
    print(f"✅ Bot online as {bot.user}")
    os.makedirs("local_emojis", exist_ok=True)
    threading.Thread(target=terminal_loop, args=(asyncio.get_event_loop(),), daemon=True).start()

if __name__ == "__main__":
    bot.run(TOKEN)