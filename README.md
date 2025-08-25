# Discord Bot for Railway

This is a Discord bot that checks player activity.

## 🚀 Deployment on Railway

1. Clone this repository to GitHub (or GitLab).
2. Connect the repo to Railway.
3. Add the following **Environment Variables** in Railway's Variables tab:

- `DISCORD_TOKEN` = your bot token from Discord Developer Portal
- `DISCORD_CHANNEL_ID` = the numeric channel ID

4. Deploy! Railway will install dependencies from `requirements.txt` and run the bot using the `Procfile`.

## Files

- `bsgo_discord_bot_direct.py` — main bot code
- `requirements.txt` — Python dependencies
- `Procfile` — tells Railway how to run the bot
- `runtime.txt` — specifies Python version (3.11.9)
