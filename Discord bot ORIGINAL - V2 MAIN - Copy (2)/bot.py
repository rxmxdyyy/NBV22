"""
Futures News Bias Bot v2.1 — Discord
NQ | ES | GC — Macro context only. No trade execution.

Hosting on your own PC:
  set DISCORD_TOKEN=your-token-here
  set BIAS_CHANNEL_ID=your-channel-id
  python bot.py
"""

import asyncio
import os
import sys
import discord
from discord.ext import commands, tasks
from discord import app_commands
from datetime import datetime, time
import pytz

# Windows event loop fix — must be set before anything else async
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from bias_engine import run_full_bias_analysis
from embed_builder import build_bias_embed, build_why_embed, build_events_embed

# ── Config ────────────────────────────────────────────────────────────────────
TOKEN      = os.getenv("DISCORD_TOKEN", "MTQ3NzkwMTg5NjQ5OTg1OTU3OQ.GlWwjF.MLXSpZiyRdMBeI9iZkEdOZuf43s6TVOTQRY0t4")
CHANNEL_ID = int(os.getenv("BIAS_CHANNEL_ID", "1477903978712010831"))
DAILY_TIME = time(hour=7, minute=0, tzinfo=pytz.timezone("America/New_York"))

if not TOKEN:
    raise RuntimeError(
        "DISCORD_TOKEN not set. Run: set DISCORD_TOKEN=your-token-here"
    )

# ── Bot setup ─────────────────────────────────────────────────────────────────
intents = discord.Intents.default()
bot     = commands.Bot(command_prefix="!", intents=intents)
tree    = bot.tree

# Analysis timeout — Discord allows up to 15 min on followups but we cap at 5
ANALYSIS_TIMEOUT = 300  # seconds


async def _safe_analysis(hours=None):
    """Run analysis in a thread with a timeout. Returns result or raises."""
    if hours is not None:
        return await asyncio.wait_for(
            asyncio.to_thread(run_full_bias_analysis, hours),
            timeout=ANALYSIS_TIMEOUT
        )
    return await asyncio.wait_for(
        asyncio.to_thread(run_full_bias_analysis),
        timeout=ANALYSIS_TIMEOUT
    )


# ── Time-window button view ────────────────────────────────────────────────────

class TimeWindowView(discord.ui.View):
    """
    Three buttons on every /bias card: 48h | 24h | 6h.
    Each re-runs the full analysis for that lookback window and
    sends an ephemeral reply only to whoever pressed the button.
    Buttons stay live for 10 minutes then disable automatically.
    """

    def __init__(self):
        super().__init__(timeout=600)

    async def _run_and_reply(self, interaction: discord.Interaction, hours: int):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            result = await _safe_analysis(hours)
            embed  = build_bias_embed(result)
            embed.title = f"📊  FUTURES NEWS BIAS  —  {hours}h WINDOW"
            await interaction.followup.send(embed=embed, ephemeral=True)
        except asyncio.TimeoutError:
            await interaction.followup.send(
                "⏰ Analysis timed out. RSS feeds may be slow. Try again in a moment.",
                ephemeral=True
            )
        except Exception as e:
            await interaction.followup.send(
                f"❌ Error during analysis: {e}", ephemeral=True
            )

    @discord.ui.button(label="48h", style=discord.ButtonStyle.secondary, emoji="📆")
    async def btn_48h(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._run_and_reply(interaction, 48)

    @discord.ui.button(label="24h", style=discord.ButtonStyle.primary, emoji="🕒")
    async def btn_24h(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._run_and_reply(interaction, 24)

    @discord.ui.button(label="6h", style=discord.ButtonStyle.success, emoji="⚡")
    async def btn_6h(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._run_and_reply(interaction, 6)

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True


# ── Slash Commands ─────────────────────────────────────────────────────────────

@tree.command(name="bias", description="Show current futures macro bias card")
async def slash_bias(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True)
    try:
        result = await _safe_analysis()
        embed  = build_bias_embed(result)
        view   = TimeWindowView()
        await interaction.followup.send(embed=embed, view=view)
    except asyncio.TimeoutError:
        await interaction.followup.send(
            "⏰ Analysis timed out. RSS feeds may be slow. Try again in a moment."
        )
    except Exception as e:
        await interaction.followup.send(f"❌ Error: {e}")


@tree.command(name="why", description="Show full checklist breakdown for current bias")
async def slash_why(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True)
    try:
        result = await _safe_analysis()
        embeds = build_why_embed(result)
        await interaction.followup.send(embeds=embeds)
    except asyncio.TimeoutError:
        await interaction.followup.send(
            "⏰ Analysis timed out. RSS feeds may be slow. Try again in a moment."
        )
    except Exception as e:
        await interaction.followup.send(f"❌ Error: {e}")


@tree.command(name="events", description="Show today's economic events found in feeds")
async def slash_events(interaction: discord.Interaction):
    await interaction.response.defer(thinking=True)
    try:
        result = await _safe_analysis()
        embed  = build_events_embed(result)
        await interaction.followup.send(embed=embed)
    except asyncio.TimeoutError:
        await interaction.followup.send(
            "⏰ Analysis timed out. RSS feeds may be slow. Try again in a moment."
        )
    except Exception as e:
        await interaction.followup.send(f"❌ Error: {e}")


# ── Scheduled daily post ───────────────────────────────────────────────────────

@tasks.loop(time=DAILY_TIME)
async def daily_bias_post():
    if CHANNEL_ID == 0:
        return
    channel = bot.get_channel(CHANNEL_ID)
    if channel is None:
        return
    try:
        result = await _safe_analysis()
        embed  = build_bias_embed(result)
        view   = TimeWindowView()
        await channel.send(embed=embed, view=view)
    except Exception as e:
        print(f"[DAILY POST ERROR] {e}")


# ── Events ─────────────────────────────────────────────────────────────────────

@bot.event
async def on_ready():
    await tree.sync()
    daily_bias_post.start()
    print(f"[BOT] Logged in as {bot.user} -- slash commands synced. Built by Rem | v2.1")


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    bot.run(TOKEN)