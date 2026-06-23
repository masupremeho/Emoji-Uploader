import discord
from discord.ext import commands
import os, re, asyncio, random, shutil, requests, json, zipfile
from PIL import Image

# --- SECURITY ENGINE ---
MASTER_ADMIN = int(os.getenv("MASTER_ADMIN_ID")) if os.getenv("MASTER_ADMIN_ID") else None
ADMIN_IDS = [int(item.strip()) for item in os.getenv("ADMIN_IDS", "").split(",") if item.strip().isdigit()]

MAX_DIM = 128

def get_admins():
    admins = set(ADMIN_IDS)
    if MASTER_ADMIN:
        admins.add(MASTER_ADMIN)
    try:
        with open('admins.json', 'r') as f:
            admins.update(json.load(f).get("admins", []))
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return list(admins)

def save_admins(admin_list):
    with open('admins.json', 'w') as f:
        json.dump({"admins": admin_list}, f)

def is_authorized():
    async def predicate(ctx):
        return ctx.author.id in get_admins() or ctx.author.id == MASTER_ADMIN
    return commands.check(predicate)

def is_master():
    """Only the Master Admin can pass this check."""
    async def predicate(ctx):
        return ctx.author.id == MASTER_ADMIN
    return commands.check(predicate)
# -----------------------

class EmojiManager(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # --- CORE UTILITIES ---
    def sanitize_name(self, name):
        name = re.sub(r'^[\d]+[-_]?', '', name)
        name = name.split('.')[0].replace('-', '_').replace(' ', '_')
        return re.sub(r'[^a-zA-Z0-9_]', '', name)[:32].lower()

    async def upload_logic(self, ctx, folder_path, delete_after=False):
        guild = ctx.guild
        existing = [e.name.lower() for e in guild.emojis]
        valid_exts = ('.png', '.jpg', '.jpeg', '.gif')
        files = [os.path.join(root, f) for root, _, files in os.walk(folder_path) for f in files if f.lower().endswith(valid_exts)]

        total_files = len(files)
        if total_files == 0: 
            return await ctx.send("⚠️ No valid images found.")
            
        await ctx.send(f"📦 Found {total_files} files. Starting upload...")
        
        uploaded = 0
        for file_path in files:
            clean_name = self.sanitize_name(os.path.basename(file_path))
            
            if clean_name in existing: 
                total_files -= 1 
                continue 

            try:
                with open(file_path, "rb") as img:
                    await guild.create_custom_emoji(name=clean_name, image=img.read())
                    uploaded += 1
                    remaining = total_files - uploaded
                    
                    await ctx.send(f"✅ `:{clean_name}:` uploaded! ({uploaded}/{total_files} done ➔ **{remaining} left**)")
                
                if delete_after: os.remove(file_path)
                
                if uploaded % 10 == 0 and remaining > 0:
                    break_time = random.uniform(30.0, 60.0)
                    await ctx.send(f"☕ **Pacing myself...** Taking a {int(break_time)}s break. {remaining} files waiting in the queue.")
                    await asyncio.sleep(break_time)
                else:
                    await asyncio.sleep(random.uniform(4.5, 8.5))

            except discord.HTTPException as e:
                if e.status == 429: 
                    await ctx.send(f"⚠️ Rate limit reached. {total_files - uploaded} uploads remain. Retry after a short wait.")
                    raise e 
                else:
                    await ctx.send(f"❌ Error `{clean_name}`: {e.text}")
                    
        return uploaded

    # --- ADMIN MANAGEMENT COMMANDS ---
    @commands.command(name="addadmin")
    @is_master() 
    async def add_admin(self, ctx, user: discord.Member):
        """Grants a user permission to use the bot."""
        admins = get_admins()
        if user.id in admins:
            return await ctx.send(f"⚠️ {user.display_name} is already an admin.")
            
        admins.append(user.id)
        save_admins(admins)
        await ctx.send(f"👑 {user.display_name} is now an admin.")

    @commands.command(name="removeadmin")
    @is_master() 
    async def remove_admin(self, ctx, user: discord.Member):
        """Strips a user of their permissions."""
        if user.id == MASTER_ADMIN:
            return await ctx.send("❌ You cannot remove the Master Admin!")
            
        admins = get_admins()
        if user.id not in admins:
            return await ctx.send(f"❓ {user.display_name} is not currently an admin.")
            
        admins.remove(user.id)
        save_admins(admins)
        await ctx.send(f"⛔ {user.display_name} no longer has admin access.")

    @commands.command(name="admins")
    async def list_admins(self, ctx):
        """Shows who has access to the bot."""
        admins = get_admins()
        admin_mentions = [f"<@{admin_id}>" for admin_id in admins]
        await ctx.send(f"🛡️ **Current Authorized Users:**\n" + "\n".join(admin_mentions))

    # --- HELP MENU ---
    @commands.command(name="help")
    async def custom_help(self, ctx):
        embed = discord.Embed(
            title="Emoji Manager Help",
            description="Use the configured prefix or mention the bot to run commands.",
            color=discord.Color.brand_green()
        )
        
        embed.add_field(name="Upload Commands", value="`upload` (Attach a ZIP file)\n`upload [url]` (Paste a ZIP link)\nDownloads, extracts, and uploads valid images.", inline=False)
        
        embed.add_field(name="Local Folder Commands", value="`start [folder]` - Uploads files from a folder.\n`format [folder]` - Resizes images to 128x128 PNG.\n`rename [name] [folder]` - Renames files in a folder.", inline=False)
        
        embed.add_field(name="Emoji Capture", value="`steal <emoji>` - Uploads a custom emoji from chat or a replied message.", inline=False)
        
        embed.add_field(name="Admin Commands", value="`addadmin @user` / `removeadmin @user` / `admins`\n`reload` - Reloads the bot extension.\n`ping` - Checks connection.", inline=False)
        
        embed.set_footer(text="Emoji Manager bot commands.")
        await ctx.send(embed=embed)

    # --- EMOJI CAPTURE ---
    @commands.command(name="steal")
    @is_authorized()
    async def steal_emoji(self, ctx):
        """Uploads custom emojis from a message or a replied message."""
        emoji_list = []

        custom_emojis = re.findall(r'<(a?):([a-zA-Z0-9_]+):([0-9]+)>', ctx.message.content)
        for animated, name, emoji_id in custom_emojis:
            emoji_list.append(discord.PartialEmoji(name=name, animated=bool(animated), id=int(emoji_id)))

        if ctx.message.reference:
            try:
                msg = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                ref_emojis = re.findall(r'<(a?):([a-zA-Z0-9_]+):([0-9]+)>', msg.content)
                for animated, name, emoji_id in ref_emojis:
                    emoji_list.append(discord.PartialEmoji(name=name, animated=bool(animated), id=int(emoji_id)))
            except discord.NotFound:
                pass

        if not emoji_list:
            return await ctx.send("❓ Give me an emoji to steal! Reply to a message with it, or type: `steal :pepe:`")
        
        unique_emojis = list({e.id: e for e in emoji_list}.values())
        
        await ctx.send(f"Preparing to upload {len(unique_emojis)} emojis.")
        added = 0
        
        for emoji in unique_emojis:
            if any(e.name.lower() == emoji.name.lower() for e in ctx.guild.emojis):
                await ctx.send(f"⚠️ Skipped `{emoji.name}`: We already have one with that name.")
                continue
            
            try:
                image_bytes = requests.get(str(emoji.url)).content
                
                await ctx.guild.create_custom_emoji(name=emoji.name, image=image_bytes)
                added += 1
                await ctx.send(f"✅ Added `:{emoji.name}:`.")
                
                await asyncio.sleep(3.0) 
                
            except discord.HTTPException as e:
                if e.status == 429:
                    await ctx.send("⚠️ Rate limited by Discord. The command has paused. Retry after a short wait.")
                    break 
                else:
                    await ctx.send(f"❌ Failed to steal `{emoji.name}`: {e.text}")
            except Exception as e:
                await ctx.send(f"❌ Something went wrong grabbing the image: {e}")
        
        if added > 0:
            await ctx.send(f"🏁 Upload complete. Added {added} emojis.")
            
    # --- THE COMMANDS ---
    @commands.command(name="start")
    @is_authorized()
    async def start_local(self, ctx, folder: str = "local_emojis"):
        if not os.path.exists(folder):
            return await ctx.send(f"❓ Folder `{folder}` not found.")
        await ctx.send(f"🚀 **Starting Local Upload from `{folder}`...**")
        success = await self.upload_logic(ctx, folder, delete_after=False)
        await ctx.send(f"🏁 **Done!** {success} local emojis uploaded.")

    @commands.command(name="rename")
    @is_authorized()
    async def mass_rename(self, ctx, base_name: str, folder: str = "local_emojis"):
        if not os.path.exists(folder): return await ctx.send("❓ Folder not found.")
        files = os.listdir(folder)
        for idx, filename in enumerate(files, 1):
            ext = os.path.splitext(filename)[1]
            os.rename(os.path.join(folder, filename), os.path.join(folder, f"{base_name}_{idx}{ext}"))
        await ctx.send(f"✅ Renamed {len(files)} files to `{base_name}_X`.")

    @commands.command(name="format")
    @is_authorized()
    async def format_local(self, ctx, folder: str = "local_emojis"):
        if not os.path.exists(folder): return await ctx.send("❓ Folder not found.")
        files = [f for f in os.listdir(folder) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
        await ctx.send(f"⚙️ **Formatting {len(files)} images...**")
        for filename in files:
            path = os.path.join(folder, filename)
            with Image.open(path) as img:
                ratio = min(MAX_DIM / img.width, MAX_DIM / img.height)
                img = img.convert("RGBA").resize((int(img.width * ratio), int(img.height * ratio)), Image.Resampling.LANCZOS)
                new_path = os.path.join(folder, os.path.splitext(filename)[0] + ".png")
                img.save(new_path, "PNG", optimize=True)
                if not filename.lower().endswith('.png'): os.remove(path)
        await ctx.send("✅ Formatted and converted to PNG!")

    @commands.command(name="upload")
    @is_authorized()
    async def upload_all_in_one(self, ctx, url: str = None):
        target_url = url
        if ctx.message.attachments: target_url = ctx.message.attachments[0].url
        if not target_url:
            return await ctx.send("❓ Paste a link or upload a zip file.")

        if not target_url.lower().endswith(".zip"):
            return await ctx.send("⚠️ Only .zip archives are supported for this command.")

        work_dir = "emoji_temp"
        extract_dir = os.path.join(work_dir, "extracted")
        if os.path.exists(work_dir):
            shutil.rmtree(work_dir)
        os.makedirs(extract_dir, exist_ok=True)

        try:
            await ctx.send("Downloading archive...")
            archive_path = os.path.join(work_dir, "pack.zip")
            with open(archive_path, "wb") as f:
                f.write(requests.get(target_url).content)
            await ctx.send("Extracting archive...")
            with zipfile.ZipFile(archive_path, "r") as archive:
                archive.extractall(extract_dir)

            success = await self.upload_logic(ctx, extract_dir, delete_after=True)
            await ctx.send(f"Upload complete. {success} emojis added.")
        except zipfile.BadZipFile:
            await ctx.send("❌ The uploaded file is not a valid ZIP archive.")
        except Exception as e:
            await ctx.send(f"❌ Error: {e}")
        finally:
            if os.path.exists(work_dir):
                shutil.rmtree(work_dir)

    @commands.command()
    async def ping(self, ctx):
        await ctx.send("Pong! The bot is online.")

    @commands.command()
    @is_authorized()
    async def setprefix(self, ctx, new_prefix: str):
        try:
            with open('prefixes.json', 'r') as f: prefixes = json.load(f)
        except: prefixes = {}
        prefixes[str(ctx.guild.id)] = new_prefix
        with open('prefixes.json', 'w') as f: json.dump(prefixes, f)
        await ctx.send(f"✅ Prefix changed to: **{new_prefix}**")

    @commands.command(name="prefix")
    async def check_prefix(self, ctx):
        """Tells you the current prefix."""
        try:
            with open('prefixes.json', 'r') as f:
                current = json.load(f).get(str(ctx.guild.id), '`')
        except FileNotFoundError:
            current = '`'
        await ctx.send(f"Current prefix: **{current}**. You can also mention the bot to use commands.")

async def setup(bot):
    await bot.add_cog(EmojiManager(bot))