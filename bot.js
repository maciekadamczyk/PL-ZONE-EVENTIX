const {
  Client,
  GatewayIntentBits,
  Events,
  REST,
  Routes,
  SlashCommandBuilder,
  PermissionFlagsBits,
  EmbedBuilder,
  ActionRowBuilder,
  ButtonBuilder,
  ButtonStyle,
  ChannelType
} = require("discord.js");

const fs = require("node:fs");
const path = require("node:path");

// =====================================
// PL ZONE | EVENTIX
// =====================================

const TOKEN = process.env.DISCORD_TOKEN;
const CLIENT_ID = process.env.CLIENT_ID;
const GUILD_ID = process.env.GUILD_ID;

const COLOR = 0xA020F0;
const DATA_FILE = path.join(__dirname, "eventix-data.json");

if (!TOKEN || !CLIENT_ID || !GUILD_ID) {
  throw new Error("Ustaw DISCORD_TOKEN, CLIENT_ID i GUILD_ID!");
}

// =====================================
// ZAPIS DANYCH
// =====================================

function loadData() {
  try {
    if (fs.existsSync(DATA_FILE)) {
      return JSON.parse(fs.readFileSync(DATA_FILE, "utf8"));
    }
  } catch (error) {
    console.error(error);
  }

  return {
    events: {},
    players: {},
    tickets: {}
  };
}

const data = loadData();

function saveData() {
  fs.writeFileSync(DATA_FILE, JSON.stringify(data, null, 2));
}

function playerKey(guildId, userId) {
  return `${guildId}:${userId}`;
}

function getPlayer(guildId, userId) {
  const key = playerKey(guildId, userId);

  if (!data.players[key]) {
    data.players[key] = {
      points: 0,
      solved: 0,
      tickets: 0
    };
  }

  return data.players[key];
}

function normalizeAnswer(value) {
  return String(value)
    .trim()
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/ł/g, "l")
    .replace(/[^a-z0-9]/g, "");
}

// =====================================
// EMBED EVENTU
// =====================================

function createEventEmbed(event) {
  return new EmbedBuilder()
    .setColor(COLOR)
    .setTitle(`🎉 ${event.title}`)
    .setDescription(
      `${event.description}\n\n` +
      "━━━━━━━━━━━━━━━━━━━━\n" +
      "**🎟️ CHCESZ WZIĄĆ UDZIAŁ?**\n\n" +
      "Kliknij przycisk poniżej, aby otrzymać prywatny ticket eventowy.\n\n" +
      `🏆 Nagroda: **${event.reward} punktów**`
    )
    .setFooter({
      text: `PL ZONE | EVENTIX • EVENT #${event.id}`
    })
    .setTimestamp();
}

function eventButtons(eventId, disabled = false) {
  return new ActionRowBuilder().addComponents(
    new ButtonBuilder()
      .setCustomId(`eventix_join_${eventId}`)
      .setLabel("DOŁĄCZ DO EVENTU")
      .setEmoji("🎟️")
      .setStyle(ButtonStyle.Success)
      .setDisabled(disabled)
  );
}

function ticketButtons() {
  return new ActionRowBuilder().addComponents(
    new ButtonBuilder()
      .setCustomId("eventix_close")
      .setLabel("ZAMKNIJ TICKET")
      .setEmoji("🔒")
      .setStyle(ButtonStyle.Danger)
  );
}

// =====================================
// KATEGORIA TICKETÓW
// =====================================

async function getEventCategory(guild) {
  let category = guild.channels.cache.find(
    channel =>
      channel.type === ChannelType.GuildCategory &&
      channel.name === "🎟️ EVENTY"
  );

  if (!category) {
    category = await guild.channels.create({
      name: "🎟️ EVENTY",
      type: ChannelType.GuildCategory
    });
  }

  return category;
}

// =====================================
// TWORZENIE TICKETU
// =====================================

async function createTicket(interaction, event) {
  const guild = interaction.guild;

  const existing = Object.values(data.tickets).find(ticket =>
    ticket.guildId === guild.id &&
    ticket.userId === interaction.user.id &&
    ticket.eventId === event.id &&
    !ticket.closed
  );

  if (existing) {
    const channel = await guild.channels
      .fetch(existing.channelId)
      .catch(() => null);

    if (channel) {
      return interaction.reply({
        content: `Masz już ticket: ${channel}`,
        ephemeral: true
      });
    }
  }

  await interaction.deferReply({ ephemeral: true });

  const category = await getEventCategory(guild);

  const permissions = [
    {
      id: guild.roles.everyone.id,
      deny: [PermissionFlagsBits.ViewChannel]
    },
    {
      id: interaction.user.id,
      allow: [
        PermissionFlagsBits.ViewChannel,
        PermissionFlagsBits.SendMessages,
        PermissionFlagsBits.ReadMessageHistory
      ]
    },
    {
      id: interaction.client.user.id,
      allow: [
        PermissionFlagsBits.ViewChannel,
        PermissionFlagsBits.SendMessages,
        PermissionFlagsBits.ReadMessageHistory,
        PermissionFlagsBits.ManageChannels
      ]
    }
  ];

  const channel = await guild.channels.create({
    name: `event-${interaction.user.username}`
      .toLowerCase()
      .replace(/[^a-z0-9-]/g, "-")
      .slice(0, 90),
    type: ChannelType.GuildText,
    parent: category.id,
    permissionOverwrites: permissions
  });

  data.tickets[channel.id] = {
    channelId: channel.id,
    guildId: guild.id,
    eventId: event.id,
    userId: interaction.user.id,
    closed: false,
    solved: false
  };

  getPlayer(guild.id, interaction.user.id).tickets++;
  saveData();

  const embed = new EmbedBuilder()
    .setColor(COLOR)
    .setTitle("🎟️ TWÓJ TICKET EVENTOWY")
    .setDescription(
      `Witaj ${interaction.user}!\n\n` +
      `**Event:** ${event.title}\n\n` +
      `🧩 **Zagadka:**\n${event.description}\n\n` +
      "Wpisz odpowiedź na tym kanale.\n" +
      "EVENTIX sprawdzi ją automatycznie.\n\n" +
      `🏆 Nagroda: **${event.reward} punktów**`
    )
    .setFooter({ text: "PL ZONE | EVENTIX" });

  await channel.send({
    content: `${interaction.user}`,
    embeds: [embed],
    components: [ticketButtons()]
  });

  await interaction.editReply(
    `✅ Ticket utworzony: ${channel}`
  );
}

// =====================================
// KOMENDY
// =====================================

const commands = [
  new SlashCommandBuilder()
    .setName("event")
    .setDescription("Utwórz własny event")
    .setDefaultMemberPermissions(PermissionFlagsBits.ManageGuild)
    .addStringOption(option =>
      option.setName("nazwa")
        .setDescription("Nazwa wydarzenia")
        .setRequired(true)
        .setMaxLength(100)
    )
    .addStringOption(option =>
      option.setName("zagadka")
        .setDescription("Treść zagadki")
        .setRequired(true)
        .setMaxLength(1500)
    )
    .addStringOption(option =>
      option.setName("odpowiedz")
        .setDescription("Poprawna odpowiedź")
        .setRequired(true)
        .setMaxLength(100)
    )
    .addIntegerOption(option =>
      option.setName("punkty")
        .setDescription("Punkty za odpowiedź")
        .setRequired(true)
        .setMinValue(1)
        .setMaxValue(1000)
    ),

  new SlashCommandBuilder()
    .setName("event-lista")
    .setDescription("Lista aktywnych eventów"),

  new SlashCommandBuilder()
    .setName("event-zakoncz")
    .setDescription("Zakończ wydarzenie")
    .setDefaultMemberPermissions(PermissionFlagsBits.ManageGuild)
    .addIntegerOption(option =>
      option.setName("id")
        .setDescription("ID wydarzenia")
        .setRequired(true)
        .setMinValue(1)
    ),

  new SlashCommandBuilder()
    .setName("profil")
    .setDescription("Pokaż profil eventowy")
    .addUserOption(option =>
      option.setName("uzytkownik")
        .setDescription("Profil użytkownika")
    ),

  new SlashCommandBuilder()
    .setName("ranking")
    .setDescription("Ranking uczestników"),

  new SlashCommandBuilder()
    .setName("pomoc")
    .setDescription("Pomoc EVENTIX")
].map(command => command.toJSON());

// =====================================
// URUCHOMIENIE BOTA
// =====================================

const client = new Client({
  intents: [
    GatewayIntentBits.Guilds,
    GatewayIntentBits.GuildMessages,
    GatewayIntentBits.MessageContent
  ]
});

client.once(Events.ClientReady, async bot => {
  await bot.user.setPresence({
    status: "dnd",
    activities: [{
      name: "👀 Oglądam eventy na PL ZONE",
      type: 3
    }]
  });

  console.log("PL ZONE | EVENTIX ONLINE");
  console.log(`Zalogowano jako ${bot.user.tag}`);
});

async function registerCommands() {
  const rest = new REST({ version: "10" }).setToken(TOKEN);

  await rest.put(
    Routes.applicationGuildCommands(CLIENT_ID, GUILD_ID),
    { body: commands }
  );

  console.log("Komendy EVENTIX zarejestrowane.");
}

// =====================================
// OBSŁUGA PRZYCISKÓW I KOMEND
// =====================================

client.on(Events.InteractionCreate, async interaction => {
  try {
    if (interaction.isButton()) {

      // DOŁĄCZANIE DO EVENTU
      if (interaction.customId.startsWith("eventix_join_")) {
        const id = interaction.customId.replace(
          "eventix_join_", ""
        );

        const event = data.events[id];

        if (!event || !event.active) {
          return interaction.reply({
            content: "Ten event jest zakończony.",
            ephemeral: true
          });
        }

        return createTicket(interaction, event);
      }

      // ZAMYKANIE TICKETU
      if (interaction.customId === "eventix_close") {
        const ticket = data.tickets[interaction.channelId];

        if (!ticket || ticket.closed) {
          return interaction.reply({
            content: "To nie jest aktywny ticket.",
            ephemeral: true
          });
        }

        const isOwner = interaction.user.id === ticket.userId;
        const isStaff = interaction.memberPermissions?.has(
          PermissionFlagsBits.ManageChannels
        );

        if (!isOwner && !isStaff) {
          return interaction.reply({
            content: "Nie możesz zamknąć tego ticketu.",
            ephemeral: true
          });
        }

        ticket.closed = true;
        saveData();

        await interaction.reply("🔒 Ticket zostanie zamknięty za 3 sekundy.");

        setTimeout(() => {
          interaction.channel.delete().catch(console.error);
        }, 3000);

        return;
      }
    }

    if (!interaction.isChatInputCommand()) return;

    // TWORZENIE EVENTU
    if (interaction.commandName === "event") {
      const title = interaction.options.getString("nazwa");
      const description = interaction.options.getString("zagadka");
      const answer = interaction.options.getString("odpowiedz");
      const reward = interaction.options.getInteger("punkty");

      const id = String(Date.now());

      const event = {
        id,
        guildId: interaction.guildId,
        channelId: interaction.channelId,
        title,
        description,
        answer,
        reward,
        active: true,
        createdAt: new Date().toISOString()
      };

      data.events[id] = event;
      saveData();

      await interaction.channel.send({
        embeds: [createEventEmbed(event)],
        components: [eventButtons(id)]
      });

      return interaction.reply({
        content: `✅ Utworzono event **${title}**!`,
        ephemeral: true
      });
    }

    // LISTA EVENTÓW
    if (interaction.commandName === "event-lista") {
      const events = Object.values(data.events)
        .filter(event =>
          event.guildId === interaction.guildId &&
          event.active
        );

      const embed = new EmbedBuilder()
        .setColor(COLOR)
        .setTitle("📅 AKTYWNE EVENTY • PL ZONE")
        .setDescription(
          events.length
            ? events.map(event =>
                `**#${event.id} — ${event.title}**\n` +
                `🏆 ${event.reward} pkt`
              ).join("\n\n")
            : "Brak aktywnych eventów."
        )
        .setFooter({ text: "PL ZONE | EVENTIX" });

      return interaction.reply({
        embeds: [embed],
        ephemeral: true
      });
    }

    // ZAKOŃCZENIE EVENTU
    if (interaction.commandName === "event-zakoncz") {
      const id = String(interaction.options.getInteger("id"));
      const event = data.events[id];

      if (!event || !event.active ||
          event.guildId !== interaction.guildId) {
        return interaction.reply({
          content: "Nie znaleziono aktywnego eventu.",
          ephemeral: true
        });
      }

      event.active = false;
      saveData();

      return interaction.reply(
        `✅ Event **${event.title}** został zakończony.`
      );
    }

    // PROFIL
    if (interaction.commandName === "profil") {
      const user = interaction.options.getUser("uzytkownik")
        || interaction.user;

      const player = getPlayer(interaction.guildId, user.id);

      const embed = new EmbedBuilder()
        .setColor(COLOR)
        .setTitle(`👤 PROFIL EVENTIX • ${user.username}`)
        .setThumbnail(user.displayAvatarURL())
        .addFields(
          {
            name: "⭐ Punkty",
            value: String(player.points),
            inline: true
          },
          {
            name: "🏆 Rozwiązane eventy",
            value: String(player.solved),
            inline: true
          },
          {
            name: "🎟️ Tickety",
            value: String(player.tickets),
            inline: true
          }
        )
        .setFooter({ text: "PL ZONE | EVENTIX" });

      return interaction.reply({
        embeds: [embed],
        ephemeral: true
      });
    }

    // RANKING
    if (interaction.commandName === "ranking") {
      const prefix = `${interaction.guildId}:`;

      const players = Object.entries(data.players)
        .filter(([key]) => key.startsWith(prefix))
        .map(([key, player]) => ({
          userId: key.slice(prefix.length),
          ...player
        }))
        .sort((a, b) => b.points - a.points)
        .slice(0, 10);

      const lines = await Promise.all(
        players.map(async (player, index) => {
          const member = await interaction.guild.members
            .fetch(player.userId)
            .catch(() => null);

          const name = member
            ? member.displayName
            : player.userId;

          const medals = ["🥇", "🥈", "🥉"];

          return `${medals[index] || `${index + 1}.`} **${name}** — ⭐ ${player.points} pkt`;
        })
      );

      const embed = new EmbedBuilder()
        .setColor(COLOR)
        .setTitle("🏆 TOP 10 • EVENTIX")
        .setDescription(
          lines.length
            ? lines.join("\n")
            : "Ranking jest jeszcze pusty."
        );

      return interaction.reply({ embeds: [embed] });
    }

    // POMOC
    if (interaction.commandName === "pomoc") {
      const embed = new EmbedBuilder()
        .setColor(COLOR)
        .setTitle("📚 POMOC • PL ZONE EVENTIX")
        .addFields(
          {
            name: "🎉 Eventy",
            value:
              "`/event` — utwórz wydarzenie\n" +
              "`/event-lista` — lista wydarzeń\n" +
              "`/event-zakoncz` — zakończ event"
          },
          {
            name: "🏆 Profile",
            value:
              "`/profil` — profil uczestnika\n" +
              "`/ranking` — ranking punktów"
          }
        )
        .setFooter({ text: "PL ZONE | EVENTIX" });

      return interaction.reply({
        embeds: [embed],
        ephemeral: true
      });
    }

  } catch (error) {
    console.error("Błąd:", error);

    const message = "Wystąpił błąd. Sprawdź logi hostingu.";

    if (interaction.replied || interaction.deferred) {
      await interaction.followUp({
        content: message,
        ephemeral: true
      }).catch(() => {});
    } else {
      await interaction.reply({
        content: message,
        ephemeral: true
      }).catch(() => {});
    }
  }
});

// =====================================
// SPRAWDZANIE ODPOWIEDZI
// =====================================

client.on(Events.MessageCreate, async message => {
  if (!message.guild || message.author.bot) return;

  const ticket = data.tickets[message.channelId];

  if (!ticket || ticket.closed || ticket.solved) return;
  if (message.author.id !== ticket.userId) return;

  const event = data.events[ticket.eventId];

  if (!event) return;

  if (
    normalizeAnswer(message.content) ===
    normalizeAnswer(event.answer)
  ) {
    ticket.solved = true;

    const player = getPlayer(
      message.guild.id,
      message.author.id
    );

    player.points += event.reward;
    player.solved++;

    saveData();

    const embed = new EmbedBuilder()
      .setColor(0x2ECC71)
      .setTitle("🎉 POPRAWNA ODPOWIEDŹ!")
      .setDescription(
        `Gratulacje ${message.author}!\n\n` +
        `Zdobywasz **${event.reward} punktów**!\n` +
        "Twój profil został zaktualizowany."
      )
      .setFooter({ text: "PL ZONE | EVENTIX" });

    await message.reply({ embeds: [embed] });

  } else {
    await message.reply(
      "❌ Niepoprawna odpowiedź. Spróbuj ponownie!"
    );
  }
});

// =====================================
// START
// =====================================

(async () => {
  try {
    await registerCommands();
    await client.login(TOKEN);
  } catch (error) {
    console.error("Błąd uruchamiania EVENTIX:", error);
    process.exitCode = 1;
  }
})();
