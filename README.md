# Emoji Uploader Bot

A small Discord bot for uploading custom emojis to a server.

## What this bot does
- Loads a command prefix from `prefixes.json` or uses bot mentions.
- Uploads emojis from a local folder with `start [folder]`.
- Resizes local images with `format [folder]`.
- Renames files in a folder with `rename [name] [folder]`.
- Uploads emojis from a ZIP archive with `upload`.
- Captures emojis from chat using `steal <emoji>` and uploads them.
- Manages admin permissions with `addadmin`, `removeadmin`, and `admins`.

## Setup
1. Install Python 3.11 or newer.
2. Install dependencies:
   ```bash
   python -m pip install -U discord.py pillow requests
   ```
3. Create a `.env` file or set environment variables:
   - `DISCORD_TOKEN` - your bot token
   - `MASTER_ADMIN_ID` - your Discord user ID
   - `ADMIN_IDS` - comma-separated additional admin IDs

4. Use the provided `.env.example` as a template.

## Run
```bash
python main.py
```

## Notes
- The bot requires `message_content` and `members` intents.
- `admins.json` can store extra admin IDs, but environment variables are the primary source.
- `l/` and `local_emojis/` are no longer included in the repository.
- Keep your bot token private and do not commit it.

## Command overview
- `help` - show available commands
- `ping` - check bot status
- `start [folder]` - upload local emoji files
- `format [folder]` - convert images to 128x128 PNG
- `rename [name] [folder]` - rename files in a folder
- `upload` - upload emojis from a ZIP file or URL
- `steal <emoji>` - upload a custom emoji from chat
- `addadmin @user` / `removeadmin @user` - admin access control
- `admins` - list authorized users
- `reload` - reload the emoji manager cog
- `setprefix [prefix]` - change the command prefix

## Discord limits
- Custom emoji file size must be under 256 KB.
- Emoji names must be unique per server and max 32 characters.
- Discord may rate limit uploads; the bot includes delays to avoid hitting them too fast.
