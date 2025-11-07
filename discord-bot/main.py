
# main.py
import os
import json
import discord
from discord.ext import commands
from discord import app_commands
from dotenv import load_dotenv

# ===== 기본 설정 =====
PREFIX_TAG = "관전_"                     # ← 접두사만 다룸(닉 본문은 그대로)
PANEL_TITLE = "관전 모드 패널"
CONFIG_FILE = "panel_config.json"
AUTO_DELETE_SEC = 5.0                   # 안내 메시지 자동 삭제 시간(초)
# =====================

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")

intents = discord.Intents.default()
intents.message_content = True          # 접두사 명령(!ping) 쓰면 Bot 탭의 Message Content Intent ON
bot = commands.Bot(command_prefix="!", intents=intents)

# ===== 설정 저장/로드 =====
def load_config():
    if not os.path.exists(CONFIG_FILE):
        return {}
    with open(CONFIG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=4)

panel_channel_map = load_config()

# ===== 유틸 =====
def strip_all_prefixes(name: str) -> str:
    """여러 번 붙은 관전_ 접두사를 전부 제거."""
    while name.startswith(PREFIX_TAG):
        name = name[len(PREFIX_TAG):]
    return name

def pick_panel_channel(guild: discord.Guild) -> discord.TextChannel | None:
    """채널 이름/권한 기반 자동 탐색."""
    name_priority = ["관전-봇", "관전", "관전-패널", "spectate", "observer", "general", "일반"]
    me = guild.me
    channels = [c for c in guild.text_channels if c.permissions_for(me).send_messages]
    if not channels:
        return None
    for wanted in name_priority:
        for ch in channels:
            if wanted in ch.name.lower():
                return ch
    return sorted(channels, key=lambda c: c.position)[0]

async def ensure_panel_once(guild: discord.Guild):
    """기존 패널 있으면 유지, 없으면 자동 설치."""
    channel = None
    gid = str(guild.id)
    if gid in panel_channel_map:
        cid = panel_channel_map[gid]
        ch = guild.get_channel(cid)
        if ch and ch.permissions_for(guild.me).send_messages:
            channel = ch
    if channel is None:
        channel = pick_panel_channel(guild)
    if channel is None:
        print(f"⚠️ {guild.name}: 패널 전송 가능한 채널 없음")
        return
    try:
        async for msg in channel.history(limit=20):
            if msg.author == guild.me and msg.embeds:
                emb = msg.embeds[0]
                if emb.title == PANEL_TITLE:
                    print(f"✅ {guild.name}: 기존 패널 유지 ({channel.name})")
                    return
    except Exception:
        pass
    embed = discord.Embed(
        title=PANEL_TITLE,
        description="버튼으로 닉네임 앞에 `관전_`을 붙이거나 뗄 수 있어요.\n본인 닉네임 본문은 변경하지 않습니다."
    )
    await channel.send(embed=embed, view=SpectateView())
    print(f"✅ {guild.name}: 패널 자동 설치 ({channel.name})")

# ===== 버튼 뷰 =====
class SpectateView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    # 활성화: 접두사 전부 제거 후 한 번만 붙이기. 닉 본문은 유지.
    @discord.ui.button(label="활성화", style=discord.ButtonStyle.success, custom_id="spectate_on")
    async def activate(self, interaction: discord.Interaction, button: discord.ui.Button):
        member: discord.Member = interaction.user
        me: discord.Member = interaction.guild.me

        if member.guild.owner_id == member.id:
            await interaction.response.send_message("서버 소유자는 자동 닉변이 불가해요.", delete_after=AUTO_DELETE_SEC)
            return
        if not interaction.app_permissions.manage_nicknames:
            await interaction.response.send_message("봇에 닉네임 변경 권한이 없어요.", delete_after=AUTO_DELETE_SEC)
            return
        if me.top_role <= member.top_role:
            await interaction.response.send_message("봇 역할이 당신보다 아래라 닉을 못 바꿔요.", delete_after=AUTO_DELETE_SEC)
            return

        base = member.nick if member.nick else member.name
        clean = strip_all_prefixes(base)
        new_nick = PREFIX_TAG + clean

        if member.nick == new_nick:
            await interaction.response.send_message("이미 관전_이 붙어 있어요 ✅", delete_after=AUTO_DELETE_SEC)
            return

        try:
            await member.edit(nick=new_nick, reason="관전 활성화")
            await interaction.response.send_message("관전_을 붙였습니다.", delete_after=AUTO_DELETE_SEC)
        except discord.HTTPException as e:
            await interaction.response.send_message(f"닉 변경 실패: {e}", delete_after=AUTO_DELETE_SEC)

    # 비활성화: 접두사 전부 제거. 닉 본문은 유지. 절대 None으로 돌리지 않음.
    @discord.ui.button(label="비활성화", style=discord.ButtonStyle.danger, custom_id="spectate_off")
    async def deactivate(self, interaction: discord.Interaction, button: discord.ui.Button):
        member: discord.Member = interaction.user
        me: discord.Member = interaction.guild.me

        if member.guild.owner_id == member.id:
            await interaction.response.send_message("서버 소유자는 자동 해제가 불가해요.", delete_after=AUTO_DELETE_SEC)
            return
        if not interaction.app_permissions.manage_nicknames:
            await interaction.response.send_message("봇에 닉네임 변경 권한이 없어요.", delete_after=AUTO_DELETE_SEC)
            return
        if me.top_role <= member.top_role:
            await interaction.response.send_message("봇 역할이 당신보다 아래라 닉을 못 바꿔요.", delete_after=AUTO_DELETE_SEC)
            return

        current = member.nick if member.nick else member.name
        clean = strip_all_prefixes(current)

        if current == clean:
            await interaction.response.send_message("이미 관전_이 없습니다 ✅", delete_after=AUTO_DELETE_SEC)
            return

        try:
            await member.edit(nick=clean, reason="관전 비활성화")
            await interaction.response.send_message("관전_을 뗐습니다.", delete_after=AUTO_DELETE_SEC)
        except discord.HTTPException as e:
            await interaction.response.send_message(f"닉 변경 실패: {e}", delete_after=AUTO_DELETE_SEC)

# ===== 이벤트 =====
@bot.event
async def on_ready():
    print(f"✅ Bot is online as {bot.user}")
    bot.add_view(SpectateView())  # 재시작해도 버튼 유지

    try:
        synced = await bot.tree.sync()  # 전역 슬래시 등록
        print(f"✅ Global slash commands synced: {len(synced)}")
    except Exception as e:
        print(f"❌ Slash sync error: {e}")

    for guild in bot.guilds:
        await ensure_panel_once(guild)

@bot.event
async def on_guild_join(guild: discord.Guild):
    print(f"🆕 Joined guild: {guild.name}")
    try:
        await bot.tree.sync(guild=guild)  # 초대 직후 즉시 반영
        print(f"✅ Slash synced to {guild.name}")
    except Exception as e:
        print(f"⚠️ Guild sync failed: {e}")
    await ensure_panel_once(guild)

# ===== 설정 명령 =====
@bot.tree.command(name="관전채널설정", description="관전 패널을 띄울 채널을 지정합니다.")
@app_commands.checks.has_permissions(manage_guild=True)
async def set_panel_channel(interaction: discord.Interaction, channel: discord.TextChannel):
    panel_channel_map[str(interaction.guild_id)] = channel.id
    save_config(panel_channel_map)
    await interaction.response.send_message(
        f"✅ 앞으로 관전 패널은 {channel.mention} 에 표시됩니다.",
        ephemeral=True
    )
    await ensure_panel_once(interaction.guild)

# ===== 테스트 명령(선택) =====
@bot.command
async def ping(ctx):
    await ctx.send("Pong!")

# ===== 실행 =====
if not TOKEN: 
    raise RuntimeError("DISCORD_TOKEN이 비어있어요 (.env 확인)")
bot.run(TOKEN)

