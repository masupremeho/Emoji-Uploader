import discord
from discord.ext import commands
import os, re, asyncio, random, shutil, requests, patoolib, json
from PIL import Image

# --- SECURITY ENGINE ---
MASTER_ADMIN = 705721612942704650 # Your Discord ID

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
            
        await ctx.send(f"📦 **Found {total_files} files.** Starting the engine...")
        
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
                    await ctx.send(f"⚠️ **Locked out!** Discord hit the brakes. We still have **{total_files - uploaded} emojis** left to go. Leave it running, it'll auto-resume when the ban lifts. brah.")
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
            return await ctx.send(f"⚠️ **{user.display_name}** is already an admin, brah.")
            
        admins.append(user.id)
        save_admins(admins)
        await ctx.send(f"👑 **{user.display_name}** has been granted Goated Admin privileges!")

    @commands.command(name="removeadmin")
    @is_master() 
    async def remove_admin(self, ctx, user: discord.Member):
        """Strips a user of their permissions."""
        if user.id == MASTER_ADMIN:
            return await ctx.send("❌ You cannot remove the Master Admin!")
            
        admins = get_admins()
        if user.id not in admins:
            return await ctx.send(f"❓ **{user.display_name}** is not currently an admin.")
            
        admins.remove(user.id)
        save_admins(admins)
        await ctx.send(f"⛔ **{user.display_name}** has been stripped of their permissions.")

    @commands.command(name="admins")
    async def list_admins(self, ctx):
        """Shows who has access to the bot."""
        admins = get_admins()
        admin_mentions = [f"<@{admin_id}>" for admin_id in admins]
        await ctx.send(f"🛡️ **Current Authorized Users:**\n" + "\n".join(admin_mentions))

    # --- THE GOATED HELP MENU ---
    @commands.command(name="help")
    async def custom_help(self, ctx):
        embed = discord.Embed(
            title="🐐 Emoji Master Command Center", 
            description="You can use your prefix (e.g. **`**) OR just **@mention** me to run commands!", 
            color=discord.Color.brand_green()
        )
        
        embed.add_field(name="🌐 The All-In-One Online Upload", value="`upload` (Attach a ZIP file)\n`upload [url]` (Paste a ZIP link)\n*Downloads, extracts, uploads, and cleans up.*", inline=False)
        
        embed.add_field(name="📁 Local Folder Commands", value="`start [folder]` - Uploads pre-existing files.\n`format [folder]` - Resizes to 128x128 PNG.\n`rename [name] [folder]` - Mass renames files.\n*(Note: Leaves `[folder]` blank to use `local_emojis`).*", inline=False)
        
        embed.add_field(name="🥷 The Heist", value="`steal <emoji>` - Snatches an emoji from chat.\n*(Pro tip: Reply to a message containing emojis and type `steal` to grab them all!)*", inline=False)
        
        embed.add_field(name="⚙️ Admin & Core", value="`addadmin @user` / `removeadmin @user` / `admins`\n`setprefix [prefix]` / `prefix`\n`reload` - Hot-updates the bot code.\n`ping` - Checks connection.", inline=False)
        
        embed.set_footer(text="Built for the ultimate emoji manager. brah.")
        await ctx.send(embed=embed)

    # --- THE BULLETPROOF HEIST ---
    @commands.command(name="steal")
    @is_authorized()
    async def steal_emoji(self, ctx):
        """Snatches custom emojis straight out of the chat or from a replied message."""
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
        
        await ctx.send(f"🥷 **Planning the heist for {len(unique_emojis)} emojis...**")
        added = 0
        
        for emoji in unique_emojis:
            if any(e.name.lower() == emoji.name.lower() for e in ctx.guild.emojis):
                await ctx.send(f"⚠️ Skipped `{emoji.name}`: We already have one with that name.")
                continue
            
            try:
                image_bytes = requests.get(str(emoji.url)).content
                
                await ctx.guild.create_custom_emoji(name=emoji.name, image=image_bytes)
                added += 1
                await ctx.send(f"✅ **Stolen!** Successfully added `:{emoji.name}:`")
                
                await asyncio.sleep(3.0) 
                
            except discord.HTTPException as e:
                if e.status == 429:
                    await ctx.send("⚠️ **Rate limited!** Discord caught us. The heist is paused to protect the bot. brah.")
                    break 
                else:
                    await ctx.send(f"❌ Failed to steal `{emoji.name}`: {e.text}")
            except Exception as e:
                await ctx.send(f"❌ Something went wrong grabbing the image: {e}")
        
        if added > 0:
            await ctx.send(f"🏁 **Heist complete.** Snatched {added} emojis for the server. brah.")
            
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
        if not target_url: return await ctx.send("❓ Paste a link or upload a zip.")

        work_dir = "emoji_temp"
        extract_dir = os.path.join(work_dir, "extracted")
        if os.path.exists(work_dir): shutil.rmtree(work_dir)
        os.makedirs(extract_dir)

        try:
            await ctx.send("📥 **Downloading archive...**")
            archive_path = os.path.join(work_dir, "pack.archive")
            with open(archive_path, "wb") as f: f.write(requests.get(target_url).content)
            await ctx.send("📦 **Extracting...**")
            patoolib.extract_archive(archive_path, outdir=extract_dir, verbosity=-1)
            
            success = await self.upload_logic(ctx, extract_dir, delete_after=True)
            await ctx.send(f"🏁 **Complete!** {success} emojis added.")
        except Exception as e:
            await ctx.send(f"❌ **Error:** {e}")
        finally:
            if os.path.exists(work_dir): shutil.rmtree(work_dir)

    @commands.command()
    async def ping(self, ctx):
        await ctx.send("🏓 **Pong!** I am online and Goated.")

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
        await ctx.send(f"🐐 My current prefix here is: **{current}**\nYou can also just @mention me instead! brah.")

async def setup(bot):
    await bot.add_cog(EmojiManager(bot))