#!/bin/bash
# Discord bot install script (runs in ghcr.io/pterodactyl/installers:debian as root).
# Supports Node.js (discord.js) and Python (discord.py) bots. With no git
# repository it writes a small working starter bot for the chosen language.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

BOT_LANGUAGE="${BOT_LANGUAGE:-node}"
GIT_ADDRESS="${GIT_ADDRESS:-}"
BRANCH="${BRANCH:-}"
USERNAME="${USERNAME:-}"
ACCESS_TOKEN="${ACCESS_TOKEN:-}"

apt-get update -qq
apt-get install -y -qq --no-install-recommends git ca-certificates >/dev/null

mkdir -p /mnt/server
cd /mnt/server

if [ -n "$GIT_ADDRESS" ]; then
    case "$GIT_ADDRESS" in
        *.git) ;;
        *) GIT_ADDRESS="${GIT_ADDRESS}.git" ;;
    esac
    if [ -n "$USERNAME" ] && [ -n "$ACCESS_TOKEN" ]; then
        GIT_ADDRESS="https://${USERNAME}:${ACCESS_TOKEN}@${GIT_ADDRESS#https://}"
    fi
    if [ -d .git ]; then
        git pull --ff-only
    elif [ -z "$(ls -A)" ]; then
        echo "Cloning ${GIT_ADDRESS%%@*}..."
        if [ -n "$BRANCH" ]; then
            git clone --depth 1 --single-branch --branch "$BRANCH" "$GIT_ADDRESS" .
        else
            git clone --depth 1 "$GIT_ADDRESS" .
        fi
    else
        echo "/mnt/server is not empty and not a git repository; skipping clone." >&2
    fi
elif [ "$BOT_LANGUAGE" = "python" ] && [ ! -f bot.py ]; then
    echo "Writing starter discord.py bot"
    echo "discord.py>=2.4" > requirements.txt
    cat > bot.py <<'EOF'
import os

import discord

intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = discord.app_commands.CommandTree(client)


@tree.command(description="Check that the bot is alive")
async def ping(interaction: discord.Interaction) -> None:
    await interaction.response.send_message(f"Pong! {round(client.latency * 1000)} ms")


@client.event
async def on_ready() -> None:
    await tree.sync()
    print(f"Logged in as {client.user}", flush=True)


client.run(os.environ["DISCORD_TOKEN"])
EOF
elif [ "$BOT_LANGUAGE" = "node" ] && [ ! -f package.json ]; then
    echo "Writing starter discord.js bot"
    cat > package.json <<'EOF'
{
  "name": "pterodactyl-discord-bot",
  "version": "1.0.0",
  "private": true,
  "main": "bot.js",
  "scripts": { "start": "node bot.js" },
  "dependencies": { "discord.js": "^14.16.0" }
}
EOF
    cat > bot.js <<'EOF'
const { Client, Events, GatewayIntentBits, SlashCommandBuilder } = require("discord.js");

const client = new Client({ intents: [GatewayIntentBits.Guilds] });
const ping = new SlashCommandBuilder().setName("ping").setDescription("Check that the bot is alive");

client.once(Events.ClientReady, async (c) => {
  await c.application.commands.set([ping]);
  console.log(`Logged in as ${c.user.tag}`);
});

client.on(Events.InteractionCreate, async (interaction) => {
  if (interaction.isChatInputCommand() && interaction.commandName === "ping") {
    await interaction.reply(`Pong! ${client.ws.ping} ms`);
  }
});

client.login(process.env.DISCORD_TOKEN);
EOF
fi

# Dependencies are installed on first start by the startup command, because
# only the runtime image (Node or Python yolk) has npm/pip.
chown -R 988:988 /mnt/server 2>/dev/null || true
echo "Install complete (${BOT_LANGUAGE})"
