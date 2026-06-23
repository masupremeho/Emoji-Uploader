import discord
from discord.ext import commands
import json, threading, asyncio, os

# --- SECURITY ENGINE ---
TOKEN = os.getenv('DISCORD_TOKEN')  # Set via environment variable, no hardcoded token in repo
MASTER_ADMIN = 705721612942704650 # Your Discord User ID

def get_admins():
    try:
        with open('admins.json', 'r') as f:
            return json.load(f).get("admins", [MASTER_ADMIN])
    except FileNotFoundError:
        return [MASTER_ADMIN]

def is_authorized():
    async def predicate(ctx):
        # Checks if they are in the JSON file OR if they are the Master Admin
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
            
    # This magic line allows you to use either the saved prefix OR @BotName!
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
        await ctx.send("🔄 **Code Hot-Reloaded successfully!** New features are live. brah.")
    except Exception as e:
        await ctx.send(f"❌ **Failed to reload:** {e}")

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