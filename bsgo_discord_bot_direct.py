import os
import discord
from discord.ext import commands, tasks
import requests
from bs4 import BeautifulSoup
import json

# ================== CONFIG ==================
TOKEN = os.getenv("DISCORD_TOKEN")  # <- Loaded from Railway environment
URL = "https://bsgo.fun/Services/Identity/Account/EU"
WATCHLIST_FILE = "watchlist.json"
STATE_FILE = "bot_state.json"
CHANNEL_ID = int(os.getenv("DISCORD_CHANNEL_ID", "0"))  # channel ID via env var
# ============================================

if not TOKEN:
    raise ValueError("No Discord token provided. Set DISCORD_TOKEN in Railway.")

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

# ---------------- State Helpers ----------------
def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f)

state = load_state()
last_message_id = state.get("last_message_id")

# ---------------- Watchlist Helpers ----------------
def load_watchlist():
    if os.path.exists(WATCHLIST_FILE):
        try:
            with open(WATCHLIST_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []

def save_watchlist(watchlist):
    with open(WATCHLIST_FILE, "w", encoding="utf-8") as f:
        json.dump(watchlist, f, indent=2)

# ---------------- Scraper ----------------
def fetch_players():
    try:
        resp = requests.get(URL, timeout=10)
        resp.raise_for_status()
    except Exception as e:
        print("Error fetching player list:", e)
        return []
    soup = BeautifulSoup(resp.text, "html.parser")
    rows = soup.select("table tbody tr") or soup.select("tr")
    players = []
    for row in rows:
        cols = [td.get_text(strip=True) for td in row.find_all("td")]
        if len(cols) >= 4:
            faction, pid, name, level = cols[:4]
            if level.isdigit():
                players.append({
                    "player_id": pid,
                    "name": name,
                    "faction": faction,
                    "level": int(level)
                })
    return players

# ---------------- Table Builder ----------------
def build_check_table():
    watchlist = load_watchlist()
    if not watchlist:
        return "Watchlist is empty. Add players with `!addplayer`."

    players_online = fetch_players()
    found_players = []
    for entry in watchlist:
        match = next((p for p in players_online if p["player_id"].lower() == entry.lower() or p["name"].lower() == entry.lower()), None)
        if match:
            found_players.append(match)

    if not found_players:
        return "No tracked players are currently online."

    header = f"{'Name':<20} {'ID':<12} {'Faction':<10} {'Level':<5}"
    separator = "-" * len(header)
    lines = [header, separator]
    for p in found_players:
        lines.append(f"{p['name']:<20} {p['player_id']:<12} {p['faction']:<10} {p['level']:<5}")
    return "```\n" + "\n".join(lines) + "\n```"

# ---------------- Pinning Helper ----------------
async def pin_new_table_message(msg):
    channel = bot.get_channel(CHANNEL_ID)
    if channel:
        try:
            pinned_messages = await channel.pins()
            for pinned in pinned_messages:
                if pinned.author == bot.user and pinned.id != msg.id:
                    try:
                        await pinned.unpin()
                    except Exception:
                        pass
        except Exception:
            pass
    try:
        await msg.pin()
    except Exception:
        pass

# ---------------- Table Updater ----------------
async def post_or_edit_table():
    global last_message_id, state
    channel = bot.get_channel(CHANNEL_ID)
    if not channel:
        print("Channel not found.")
        return

    table_text = build_check_table()

    if last_message_id:
        try:
            msg = await channel.fetch_message(last_message_id)
            await msg.edit(content=table_text)
            return
        except discord.NotFound:
            print("Stored table message not found (may have been deleted). Will create a new one.")
            last_message_id = None
        except Exception as e:
            print("Error fetching/editing stored message:", e)
            last_message_id = None

    try:
        sent_msg = await channel.send(table_text)
    except Exception as e:
        print("Failed to send message to channel:", e)
        return

    await pin_new_table_message(sent_msg)

    last_message_id = sent_msg.id
    state["last_message_id"] = last_message_id
    save_state(state)

# ---------------- Startup Scan ----------------
async def find_existing_table():
    global last_message_id, state
    channel = bot.get_channel(CHANNEL_ID)
    if not channel:
        print("Channel not found.")
        return

    if last_message_id:
        try:
            msg = await channel.fetch_message(last_message_id)
            return
        except Exception:
            last_message_id = None

    try:
        pinned = await channel.pins()
        for p in pinned:
            if p.author == bot.user and isinstance(p.content, str) and p.content.startswith("```"):
                last_message_id = p.id
                state["last_message_id"] = last_message_id
                save_state(state)
                print(f"Found existing pinned table message: {last_message_id}")
                return
    except Exception:
        pass

    try:
        async for message in channel.history(limit=200):
            if message.author == bot.user and isinstance(message.content, str) and message.content.startswith("```"):
                last_message_id = message.id
                state["last_message_id"] = last_message_id
                save_state(state)
                print(f"Found existing table message in history: {last_message_id}")
                return
    except Exception:
        pass

    print("No existing table found — creating a new one.")
    await post_or_edit_table()

# ---------------- Events ----------------
@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} (id: {bot.user.id})")
    await find_existing_table()
    update_table.start()

# ---------------- Auto-updater ----------------
@tasks.loop(seconds=60)
async def update_table():
    await post_or_edit_table()

# ---------------- Commands ----------------
@bot.command()
async def ping(ctx):
    await ctx.send("Pong! Bot is online.")

@bot.command()
async def addplayer(ctx, *, name_or_id):
    watchlist = load_watchlist()
    if name_or_id.lower() in [w.lower() for w in watchlist]:
        await ctx.send(f"`{name_or_id}` is already in the watchlist.")
        return
    watchlist.append(name_or_id)
    save_watchlist(watchlist)
    await ctx.send(f"Added `{name_or_id}` to watchlist.")
    await post_or_edit_table()

@bot.command()
async def removeplayer(ctx, *, name_or_id):
    watchlist = load_watchlist()
    lowered = [w.lower() for w in watchlist]
    if name_or_id.lower() in lowered:
        idx = lowered.index(name_or_id.lower())
        removed = watchlist.pop(idx)
        save_watchlist(watchlist)
        await ctx.send(f"Removed `{removed}` from watchlist.")
        await post_or_edit_table()
    else:
        await ctx.send(f"`{name_or_id}` not found in watchlist.")

@bot.command()
async def listplayers(ctx):
    watchlist = load_watchlist()
    if not watchlist:
        await ctx.send("Watchlist is empty.")
    else:
        await ctx.send("**Tracked Players:**\n" + "\n".join(watchlist))

@bot.command()
async def check(ctx):
    await post_or_edit_table()

# ---------------- Run Bot ----------------
if __name__ == "__main__":
    bot.run(TOKEN)
