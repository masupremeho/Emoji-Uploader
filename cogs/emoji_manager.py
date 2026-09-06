import os
import re
import json
import asyncio
import random
import shutil
import zipfile
import aiohttp
import discord
from discord.ext import commands
from PIL import Image

MASTER_ADMIN = int(os.getenv('MASTER_ADMIN_ID', 705721612942704650))
MAX_DIM = 128

def get_admins():
    try:
        with open('admins.json', 'r') as f:
            return json.load(f).get("admins", [MASTER_ADMIN])
    except FileNotFoundError:
        return [MASTER_ADMIN]

def save_admins(admin_list):
    with open('admins.json', 'w') as f:
        json.dump({"admins": admin_list}, f)

def is_authorized():
    async def predicate(ctx):
        return ctx.author.id in get_admins() or ctx.author.id == MASTER_ADMIN
    return commands.check(predicate)

def is_master():
    async def predicate(ctx):
        return ctx.author.id == MASTER_ADMIN
    return commands.check(predicate)

class EmojiManager(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    def sanitize_name(self, name):
        name = re.sub(r'^[\d]+[-_]?', '', name)
        name = name.split('.')[0].replace('-', '_').replace(' ', '_')
        return re.sub(r'[^a-zA-Z0-9_]', '', name)[:32].lower()

    def parse_emojis_from_text(self, text):
        parsed = []
        raw_emojis = re.findall(r'<(a?):([a-zA-Z0-9_]+):([0-9]+)>', text)
        for animated, name, emoji_id in raw_emojis:
            parsed.append(discord.PartialEmoji(name=name, animated=bool(animated), id=int(emoji_id)))
        return parsed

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

            uploaded_success = False
            retries = 0
            
            while not uploaded_success and retries < 3:
                try:
                    with open(file_path, "rb") as img:
                        await guild.create_custom_emoji(name=clean_name, image=img.read())
                        uploaded += 1
                        existing.append(clean_name) # <--- THE FIX IS HERE
                        remaining = total_files - uploaded
                        await ctx.send(f"✅ `:{clean_name}:` uploaded! ({uploaded}/{total_files} done ➔ **{remaining} left**)")
                        uploaded_success = True

                    if delete_after:
                        os.remove(file_path)

                    if uploaded % 10 == 0 and remaining > 0:
                        break_time = random.uniform(15.0, 30.0)
                        await ctx.send(f"☕ **Pacing request rate...** Taking a {int(break_time)}s break.")
                        await asyncio.sleep(break_time)
                    else:
                        await asyncio.sleep(random.uniform(2.5, 4.5))

                except discord.HTTPException as e:
                    if e.status == 429:
                        retry_after = getattr(e, 'retry_after', 10.0) + 1.0
                        await ctx.send(f"⚠️ Rate limited by Discord. Pausing for {int(retry_after)}s...")
                        await asyncio.sleep(retry_after)
                    else:
                        await ctx.send(f"❌ Error uploading `{clean_name}`: {e.text}")
                        uploaded_success = True 
                except (aiohttp.ClientError, asyncio.TimeoutError, ConnectionError):
                    retries += 1
                    await asyncio.sleep(5.0)
                    if retries == 3:
                        await ctx.send(f"❌ Network dropped while uploading `{clean_name}`. Skipping.")
                        
        return uploaded

    # --- ADVANCED MULTI-EMOJI STEAL ---
    @commands.command(name="steal")
    @is_authorized()
    async def steal_emoji(self, ctx):
        found_emojis = []

        found_emojis.extend(self.parse_emojis_from_text(ctx.message.content))

        for reaction in ctx.message.reactions:
            if isinstance(reaction.emoji, (discord.Emoji, discord.PartialEmoji)):
                found_emojis.append(reaction.emoji)

        if ctx.message.reference:
            try:
                msg = await ctx.channel.fetch_message(ctx.message.reference.message_id)
                found_emojis.extend(self.parse_emojis_from_text(msg.content))
                for reaction in msg.reactions:
                    if isinstance(reaction.emoji, (discord.Emoji, discord.PartialEmoji)):
                        found_emojis.append(reaction.emoji)
            except discord.NotFound:
                pass

        if not found_emojis:
            return await ctx.send("❓ No custom emojis detected. Send or reply to a message containing custom emojis.")

        unique_emojis = []
        seen_ids = set()
        for e in found_emojis:
            if e.id not in seen_ids:
                seen_ids.add(e.id)
                unique_emojis.append(e)

        await ctx.send(f"🔍 Found **{len(unique_emojis)}** custom emoji(s). Starting upload process...")
        added = 0
        existing_names = [e.name.lower() for e in ctx.guild.emojis]

        for emoji in unique_emojis:
            clean_name = self.sanitize_name(emoji.name)
            if clean_name in existing_names:
                continue # Silently skip existing to avoid spamming the chat

            uploaded_success = False
            retries = 0
            
            while not uploaded_success and retries < 3:
                try:
                    # BRUTE FORCE DOWNLOAD: Directly fetch the URL instead of using emoji.read()
                    async with aiohttp.ClientSession() as session:
                        async with session.get(str(emoji.url)) as resp:
                            if resp.status != 200:
                                raise Exception(f"Discord blocked download (HTTP {resp.status})")
                            image_bytes = await resp.read()

                    # Upload to your server
                    await ctx.guild.create_custom_emoji(name=clean_name, image=image_bytes)
                    added += 1
                    existing_names.append(clean_name)
                    await ctx.send(f"✅ Added `:{clean_name}:` ({added}/{len(unique_emojis)})")
                    uploaded_success = True
                    await asyncio.sleep(random.uniform(2.0, 3.5))

                except discord.HTTPException as e:
                    if e.status == 429:
                        retry_after = getattr(e, 'retry_after', 8.0) + 1.0
                        await ctx.send(f"⚠️ Rate limited. Waiting {int(retry_after)}s before resuming...")
                        await asyncio.sleep(retry_after)
                    else:
                        await ctx.send(f"❌ Failed to upload `:{clean_name}:`: {e.text}")
                        uploaded_success = True
                except Exception as e:
                    retries += 1
                    await asyncio.sleep(3.0)
                    if retries == 3:
                        # Now it will print the EXACT error telling us why it failed
                        await ctx.send(f"❌ Connection error grabbing `:{clean_name}:` ({e}). Skipping.")
                        uploaded_success = True

        await ctx.send(f"🏁 Finished! Successfully uploaded {added} emoji(s).")

    # --- MANAGEMENT COMMANDS ---
    @commands.command(name="addadmin")
    @is_master() 
    async def add_admin(self, ctx, user: discord.Member):
        admins = get_admins()
        if user.id in admins:
            return await ctx.send(f"⚠️ {user.display_name} is already an admin.")
        admins.append(user.id)
        save_admins(admins)
        await ctx.send(f"👑 {user.display_name} is now an admin.")

    @commands.command(name="removeadmin")
    @is_master() 
    async def remove_admin(self, ctx, user: discord.Member):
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
        admins = get_admins()
        admin_mentions = [f"<@{admin_id}>" for admin_id in admins]
        await ctx.send("🛡️ **Current Authorized Users:**\n" + "\n".join(admin_mentions))

    @commands.command(name="help")
    async def custom_help(self, ctx):
        embed = discord.Embed(
            title="Emoji Manager Help",
            description="Use the prefix or mention the bot to execute commands.",
            color=discord.Color.brand_green()
        )
        embed.add_field(name="Emoji Capture", value="`steal` - Scans message, reply, or reactions for multiple emojis and uploads them all.", inline=False)
        embed.add_field(name="Upload Commands", value="`upload` (Attach ZIP or paste URL)\n`start [folder]` - Uploads local folder images.", inline=False)
        embed.add_field(name="Formatting", value="`format [folder]` - Resizes images to 128x128 PNG.\n`rename [name] [folder]` - Bulk renames files.", inline=False)
        embed.add_field(name="Admin Commands", value="`addadmin @user` / `removeadmin @user` / `admins`\n`reload` - Reloads cog.", inline=False)
        embed.set_footer(text="Emoji Manager")
        await ctx.send(embed=embed)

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
        if not os.path.exists(folder):
            return await ctx.send("❓ Folder not found.")
        files = os.listdir(folder)
        for idx, filename in enumerate(files, 1):
            ext = os.path.splitext(filename)[1]
            os.rename(os.path.join(folder, filename), os.path.join(folder, f"{base_name}_{idx}{ext}"))
        await ctx.send(f"✅ Renamed {len(files)} files to `{base_name}_X`.")

    @commands.command(name="format")
    @is_authorized()
    async def format_local(self, ctx, folder: str = "local_emojis"):
        if not os.path.exists(folder):
            return await ctx.send("❓ Folder not found.")
        files = [f for f in os.listdir(folder) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
        await ctx.send(f"⚙️ **Formatting {len(files)} images...**")
        
        def process_images():
            for filename in files:
                path = os.path.join(folder, filename)
                with Image.open(path) as img:
                    ratio = min(MAX_DIM / img.width, MAX_DIM / img.height)
                    img = img.convert("RGBA").resize((int(img.width * ratio), int(img.height * ratio)), Image.Resampling.LANCZOS)
                    new_path = os.path.join(folder, os.path.splitext(filename)[0] + ".png")
                    img.save(new_path, "PNG", optimize=True)
                    if not filename.lower().endswith('.png'): 
                        os.remove(path)

        await asyncio.to_thread(process_images)
        await ctx.send("✅ Formatted and converted to PNG!")

    @commands.command(name="upload")
    @is_authorized()
    async def upload_all_in_one(self, ctx, url: str = None):
        target_url = url
        if ctx.message.attachments: 
            target_url = ctx.message.attachments[0].url
        if not target_url:
            return await ctx.send("❓ Paste a ZIP link or attach a `.zip` file.")

        work_dir = "emoji_temp"
        extract_dir = os.path.join(work_dir, "extracted")
        if os.path.exists(work_dir): 
            shutil.rmtree(work_dir)
        os.makedirs(extract_dir, exist_ok=True)

        try:
            await ctx.send("📥 Downloading archive...")
            async with aiohttp.ClientSession() as session:
                async with session.get(target_url) as resp:
                    if resp.status != 200:
                        return await ctx.send("❌ Failed to download file.")
                    archive_bytes = await resp.read()

            archive_path = os.path.join(work_dir, "pack.zip")
            with open(archive_path, "wb") as f:
                f.write(archive_bytes)

            await ctx.send("📦 Extracting archive...")
            with zipfile.ZipFile(archive_path, 'r') as zip_ref:
                zip_ref.extractall(extract_dir)

            success = await self.upload_logic(ctx, extract_dir, delete_after=True)
            await ctx.send(f" Complete. {success} emojis added.")
        except zipfile.BadZipFile:
            await ctx.send("❌ File provided is not a valid `.zip` archive.")
        except Exception as e:
            await ctx.send(f"❌ Error: {e}")
        finally:
            if os.path.exists(work_dir): 
                shutil.rmtree(work_dir)

    @commands.command()
    async def ping(self, ctx):
        await ctx.send("Pong! Bot is online.")

    @commands.command()
    @is_authorized()
    async def setprefix(self, ctx, new_prefix: str):
        try:
            with open('prefixes.json', 'r') as f: 
                prefixes = json.load(f)
        except Exception: 
            prefixes = {}
        prefixes[str(ctx.guild.id)] = new_prefix
        with open('prefixes.json', 'w') as f: 
            json.dump(prefixes, f)
        await ctx.send(f"✅ Prefix changed to: **{new_prefix}**")

async def setup(bot):
    await bot.add_cog(EmojiManager(bot))