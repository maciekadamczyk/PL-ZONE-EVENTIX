
import discord
from discord.ext import commands
from discord import app_commands
import sqlite3
import os
import re
import unicodedata
from datetime import datetime, timezone

# ==================================================
# PL ZONE EVENT - KONFIGURACJA
# ==================================================

TOKEN = "WKLEJ_TOKEN_BOTA"

GUILD_ID = 123456789012345678
EVENT_CATEGORY_ID = 123456789012345678
STAFF_ROLE_ID = 123456789012345678

DATABASE = "pl_zone_event.db"


# ==================================================
# BAZA DANYCH
# ==================================================

def connect():
    return sqlite3.connect(DATABASE)


def setup_database():
    with connect() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                reward INTEGER DEFAULT 10,
                active INTEGER DEFAULT 1,
                created_at TEXT NOT NULL
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS players (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                points INTEGER DEFAULT 0,
                played INTEGER DEFAULT 0,
                wins INTEGER DEFAULT 0,
                podiums INTEGER DEFAULT 0,
                joined_at TEXT NOT NULL,
                PRIMARY KEY (guild_id, user_id)
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS tickets (
                channel_id INTEGER PRIMARY KEY,
                event_id INTEGER NOT NULL,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                solved INTEGER DEFAULT 0
            )
        """)


def get_event(event_id):
    with connect() as con:
        return con.execute("""
            SELECT id, guild_id, title, question,
                   answer, reward, active
            FROM events
            WHERE id = ?
        """, (event_id,)).fetchone()


def get_ticket(channel_id):
    with connect() as con:
        return con.execute("""
            SELECT event_id, guild_id, user_id, solved
            FROM tickets
            WHERE channel_id = ?
        """, (channel_id,)).fetchone()


def ensure_player(guild_id, user_id):
    with connect() as con:
        con.execute("""
            INSERT OR IGNORE INTO players
            (guild_id, user_id, joined_at)
            VALUES (?, ?, ?)
        """, (
            guild_id,
            user_id,
            datetime.now(timezone.utc).isoformat()
        ))


def normalize(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(
        c for c in text
        if not unicodedata.combining(c)
    )
    return re.sub(r"[^a-z0-9]", "", text)


# ==================================================
# BOT
# ==================================================

intents = discord.Intents.default()
intents.message_content = True


class PLZoneBot(commands.Bot):

    async def setup_hook(self):
        setup_database()

        # Przywracanie przycisków wydarzeń
        with connect() as con:
            events = con.execute("""
                SELECT id FROM events
                WHERE active = 1
            """).fetchall()

        for row in events:
            self.add_view(EventView(row[0]))

        # Przywracanie przycisków ticketów
        self.add_view(TicketView())

        # Synchronizacja komend
        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()


bot = PLZoneBot(
    command_prefix="!",
    intents=intents
)


# ==================================================
# STATUS BOTA
# ==================================================

@bot.event
async def on_ready():

    await bot.change_presence(
        status=discord.Status.dnd,
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="eventy"
        )
    )

    print("================================")
    print("       PL ZONE EVENT ONLINE")
    print("================================")
    print(f"Bot: {bot.user}")
    print("Status: NIE PRZESZKADZAĆ")
    print("Aktywność: OGLĄDA EVENTY")
    print("Eventy: AKTYWNE")
    print("Tickety: AKTYWNE")
    print("Profile: AKTYWNE")
    print("Ranking: AKTYWNY")
    print("================================")


# ==================================================
# TWORZENIE TICKETU
# ==================================================

async def create_event_ticket(interaction, event):

    guild = interaction.guild

    with connect() as con:
        old = con.execute("""
            SELECT channel_id FROM tickets
            WHERE event_id = ? AND user_id = ?
        """, (
            event[0],
            interaction.user.id
        )).fetchone()

    if old:
        old_channel = guild.get_channel(old[0])

        if old_channel:
            await interaction.response.send_message(
                f"Masz już ticket: {old_channel.mention}",
                ephemeral=True
            )
            return

        with connect() as con:
            con.execute(
                "DELETE FROM tickets WHERE channel_id = ?",
                (old[0],)
            )

    await interaction.response.defer(ephemeral=True)

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(
            view_channel=False
        ),
        interaction.user: discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True
        )
    }

    if guild.me:
        overwrites[guild.me] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            manage_channels=True
        )

    if STAFF_ROLE_ID:
        role = guild.get_role(STAFF_ROLE_ID)

        if role:
            overwrites[role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                read_message_history=True
            )

    category = guild.get_channel(EVENT_CATEGORY_ID)

    if not isinstance(category, discord.CategoryChannel):
        category = None

    username = re.sub(
        r"[^a-z0-9-]",
        "-",
        interaction.user.name.lower()
    )[:25]

    try:
        channel = await guild.create_text_channel(
            name=f"event-{username}",
            category=category,
            overwrites=overwrites,
            topic=f"PL ZONE EVENT | {event[2]}"
        )

    except discord.Forbidden:
        await interaction.followup.send(
            "Bot nie ma uprawnień do tworzenia kanałów.",
            ephemeral=True
        )
        return

    except discord.HTTPException:
        await interaction.followup.send(
            "Nie udało się utworzyć ticketu.",
            ephemeral=True
        )
        return

    with connect() as con:
        con.execute("""
            INSERT INTO tickets
            (channel_id, event_id, guild_id, user_id)
            VALUES (?, ?, ?, ?)
        """, (
            channel.id,
            event[0],
            guild.id,
            interaction.user.id
        ))

    ensure_player(guild.id, interaction.user.id)

    embed = discord.Embed(
        title="🎟️ TWÓJ TICKET EVENTOWY",
        description=(
            f"Witaj {interaction.user.mention}!\n\n"
            f"**Wydarzenie:** {event[2]}\n\n"
            f"🧩 **Zagadka:**\n{event[3]}\n\n"
            "Wpisz odpowiedź na czacie.\n"
            "Bot sprawdzi ją automatycznie!"
        ),
        color=discord.Color.blurple()
    )

    embed.set_footer(text="PL ZONE EVENT")

    await channel.send(
        embed=embed,
        view=TicketView()
    )

    await interaction.followup.send(
        f"Twój ticket: {channel.mention}",
        ephemeral=True
    )


# ==================================================
# PRZYCISK DOŁĄCZANIA DO EVENTU
# ==================================================

class JoinEventButton(discord.ui.Button):

    def __init__(self, event_id):
        super().__init__(
            label="🎟️ DOŁĄCZ DO EVENTU",
            style=discord.ButtonStyle.success,
            custom_id=f"plzone_event_join_{event_id}"
        )
        self.event_id = event_id

    async def callback(self, interaction):

        event = get_event(self.event_id)

        if not event or not event[6]:
            await interaction.response.send_message(
                "To wydarzenie jest już zakończone.",
                ephemeral=True
            )
            return

        if not interaction.guild or interaction.guild.id != event[1]:
            await interaction.response.send_message(
                "To wydarzenie należy do innego serwera.",
                ephemeral=True
            )
            return

        await create_event_ticket(interaction, event)


class EventView(discord.ui.View):

    def __init__(self, event_id):
        super().__init__(timeout=None)
        self.add_item(JoinEventButton(event_id))


# ==================================================
# ZAMYKANIE TICKETÓW
# ==================================================

class CloseTicketButton(discord.ui.Button):

    def __init__(self):
        super().__init__(
            label="🔒 ZAMKNIJ TICKET",
            style=discord.ButtonStyle.danger,
            custom_id="plzone_ticket_close"
        )

    async def callback(self, interaction):

        ticket = get_ticket(interaction.channel.id)

        if not ticket:
            await interaction.response.send_message(
                "To nie jest ticket eventowy.",
                ephemeral=True
            )
            return

        owner_id = ticket[2]

        is_owner = interaction.user.id == owner_id
        is_staff = interaction.user.guild_permissions.manage_channels

        if not is_owner and not is_staff:
            await interaction.response.send_message(
                "Nie możesz zamknąć tego ticketu.",
                ephemeral=True
            )
            return

        await interaction.response.send_message(
            "🔒 Zamykanie ticketu..."
        )

        await interaction.channel.delete(
            reason="Ticket zamknięty"
        )


class TicketView(discord.ui.View):

    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(CloseTicketButton())


# ==================================================
# KOMENDA /EVENT
# ==================================================

@bot.tree.command(
    name="event",
    description="Stwórz wydarzenie PL ZONE"
)
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.describe(
    nazwa="Nazwa wydarzenia",
    zagadka="Zagadka dla uczestników",
    odpowiedz="Poprawna odpowiedź",
    punkty="Liczba punktów za rozwiązanie"
)
async def event(
    interaction: discord.Interaction,
    nazwa: app_commands.Range[str, 1, 100],
    zagadka: app_commands.Range[str, 1, 1500],
    odpowiedz: app_commands.Range[str, 1, 100],
    punkty: app_commands.Range[int, 1, 1000] = 10
):

    if interaction.guild is None:
        await interaction.response.send_message(
            "Ta komenda działa tylko na serwerze.",
            ephemeral=True
        )
        return

    with connect() as con:
        cursor = con.execute("""
            INSERT INTO events
            (guild_id, title, question, answer,
             reward, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            interaction.guild.id,
            nazwa,
            zagadka,
            odpowiedz,
            punkty,
            datetime.now(timezone.utc).isoformat()
        ))

        event_id = cursor.lastrowid

    embed = discord.Embed(
        title=f"🎉 {nazwa}",
        description=(
            f"{zagadka}\n\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🎟️ **CHCESZ WZIĄĆ UDZIAŁ?**\n\n"
            "Kliknij przycisk poniżej.\n"
            "Bot utworzy dla Ciebie prywatny ticket.\n\n"
            f"🏆 Nagroda: **{punkty} punktów**"
        ),
        color=discord.Color.blurple()
    )

    embed.set_footer(
        text=f"PL ZONE EVENT • Wydarzenie #{event_id}"
    )

    await interaction.response.send_message(
        "Wydarzenie zostało utworzone!",
        ephemeral=True
    )

    await interaction.channel.send(
        embed=embed,
        view=EventView(event_id)
    )


# ==================================================
# KOMENDA /EVENT-ZAKONCZ
# ==================================================

@bot.tree.command(
    name="event-zakoncz",
    description="Zakończ wydarzenie"
)
@app_commands.checks.has_permissions(manage_guild=True)
@app_commands.describe(
    event_id="Numer wydarzenia"
)
async def event_zakoncz(
    interaction: discord.Interaction,
    event_id: int
):

    if interaction.guild is None:
        return

    with connect() as con:
        result = con.execute("""
            UPDATE events
            SET active = 0
            WHERE id = ? AND guild_id = ? AND active = 1
        """, (
            event_id,
            interaction.guild.id
        ))

    if result.rowcount == 0:
        await interaction.response.send_message(
            "Nie znaleziono aktywnego wydarzenia.",
            ephemeral=True
        )
        return

    await interaction.response.send_message(
        f"✅ Zakończono wydarzenie #{event_id}."
    )


# ==================================================
# PROFIL GRACZA
# ==================================================

@bot.tree.command(
    name="profil",
    description="Zobacz profil uczestnika PL ZONE"
)
@app_commands.describe(
    uzytkownik="Osoba, której profil chcesz zobaczyć"
)
async def profil(
    interaction: discord.Interaction,
    uzytkownik: discord.Member = None
):

    if interaction.guild is None:
        return

    member = uzytkownik or interaction.user

    ensure_player(
        interaction.guild.id,
        member.id
    )

    with connect() as con:
        data = con.execute("""
            SELECT points, played, wins, podiums, joined_at
            FROM players
            WHERE guild_id = ? AND user_id = ?
        """, (
            interaction.guild.id,
            member.id
        )).fetchone()

    points, played, wins, podiums, joined_at = data

    embed = discord.Embed(
        title=f"👤 PROFIL • {member.display_name}",
        color=discord.Color.blurple()
    )

    embed.set_thumbnail(
        url=member.display_avatar.url
    )

    embed.add_field(
        name="⭐ Punkty",
        value=str(points),
        inline=True
    )

    embed.add_field(
        name="🎟️ Rozegrane eventy",
        value=str(played),
        inline=True
    )

    embed.add_field(
        name="🏆 Wygrane",
        value=str(wins),
        inline=True
    )

    embed.add_field(
        name="🥇 Podium",
        value=str(podiums),
        inline=True
    )

    embed.add_field(
        name="📅 W systemie od",
        value=joined_at[:10],
        inline=True
    )

    embed.set_footer(
        text="PL ZONE EVENT"
    )

    await interaction.response.send_message(
        embed=embed
    )


# ==================================================
# RANKING
# ==================================================

@bot.tree.command(
    name="ranking",
    description="Zobacz ranking PL ZONE EVENT"
)
async def ranking(interaction: discord.Interaction):

    if interaction.guild is None:
        return

    with connect() as con:
        rows = con.execute("""
            SELECT user_id, points, wins
            FROM players
            WHERE guild_id = ?
            ORDER BY points DESC, wins DESC
            LIMIT 10
        """, (
            interaction.guild.id,
        )).fetchall()

    embed = discord.Embed(
        title="🏆 RANKING PL ZONE",
        description="Najlepsi uczestnicy wydarzeń:",
        color=discord.Color.gold()
    )

    if not rows:
        embed.description = "Brak uczestników w rankingu."

    for position, row in enumerate(rows, start=1):

        member = interaction.guild.get_member(row[0])

        name = (
            member.display_name
            if member
            else f"Użytkownik {row[0]}"
        )

        embed.add_field(
            name=f"{position}. {name}",
            value=(
                f"⭐ {row[1]} punktów\n"
                f"🏆 {row[2]} wygranych"
            ),
            inline=False
        )

    await interaction.response.send_message(
        embed=embed
    )


# ==================================================
# LISTA EVENTÓW
# ==================================================

@bot.tree.command(
    name="event-lista",
    description="Zobacz aktywne wydarzenia"
)
async def event_lista(interaction: discord.Interaction):

    if interaction.guild is None:
        return

    with connect() as con:
        rows = con.execute("""
            SELECT id, title, reward
            FROM events
            WHERE guild_id = ? AND active = 1
            ORDER BY id DESC
            LIMIT 15
        """, (
            interaction.guild.id,
        )).fetchall()

    embed = discord.Embed(
        title="📅 AKTYWNE WYDARZENIA",
        color=discord.Color.blurple()
    )

    if not rows:
        embed.description = "Nie ma obecnie aktywnych wydarzeń."

    for row in rows:
        embed.add_field(
            name=f"#{row[0]} • {row[1]}",
            value=f"🏆 Nagroda: {row[2]} punktów",
            inline=False
        )

    await interaction.response.send_message(
        embed=embed
    )


# ==================================================
# SPRAWDZANIE ODPOWIEDZI
# ==================================================

@bot.event
async def on_message(message):

    if message.author.bot or not message.guild:
        return

    ticket = get_ticket(message.channel.id)

    if not ticket:
        return

    event_id, guild_id, owner_id, solved = ticket

    if message.author.id != owner_id:
        return

    if solved:
        await message.reply(
            "To wydarzenie zostało już przez Ciebie rozwiązane."
        )
        return

    event_data = get_event(event_id)

    if not event_data or not event_data[6]:
        await message.reply(
            "To wydarzenie jest już zakończone."
        )
        return

    correct_answer = event_data[4]

    if normalize(message.content) == normalize(correct_answer):

        reward = event_data[5]

        with connect() as con:
            con.execute("""
                UPDATE tickets
                SET solved = 1
                WHERE channel_id = ?
            """, (
                message.channel.id,
            ))

            con.execute("""
                UPDATE players
                SET points = points + ?,
                    played = played + 1,
                    wins = wins + 1,
                    podiums = podiums + 1
                WHERE guild_id = ? AND user_id = ?
            """, (
                reward,
                guild_id,
                owner_id
            ))

        embed = discord.Embed(
            title="🎉 POPRAWNA ODPOWIEDŹ!",
            description=(
                f"Gratulacje {message.author.mention}!\n\n"
                f"Zdobywasz **{reward} punktów**!\n"
                "Twój profil został zaktualizowany."
            ),
            color=discord.Color.green()
        )

        await message.reply(embed=embed)

    else:
        await message.reply(
            "❌ Niepoprawna odpowiedź! Spróbuj ponownie."
        )


# ==================================================
# OBSŁUGA BŁĘDÓW
# ==================================================

@bot.tree.error
async def on_app_command_error(interaction, error):

    if isinstance(error, app_commands.MissingPermissions):
        message = "Nie masz uprawnień do tej komendy."
    else:
        print("Błąd:", repr(error))
        message = "Wystąpił błąd. Sprawdź konsolę."

    if interaction.response.is_done():
        await interaction.followup.send(
            message,
            ephemeral=True
        )
    else:
        await interaction.response.send_message(
            message,
            ephemeral=True
        )


# ==================================================
# URUCHOMIENIE
# ==================================================

if TOKEN == "WKLEJ_TOKEN_BOTA":
    raise RuntimeError("Wklej token bota!")

bot.run(TOKEN)
