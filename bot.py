import os
import sqlite3
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = int(os.getenv("GUILD_ID", "0"))
DAILY_AMOUNT = int(os.getenv("DAILY_AMOUNT", "500"))
SALARY_AMOUNT = int(os.getenv("SALARY_AMOUNT", "1500"))

DB = "bank.sqlite3"

def db():
    return sqlite3.connect(DB)

def setup_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS accounts (
            user_id INTEGER PRIMARY KEY,
            balance INTEGER NOT NULL DEFAULT 0,
            last_daily TEXT,
            last_salary TEXT
        )""")

def get_balance(user_id):
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (user_id,))
        row = con.execute("SELECT balance FROM accounts WHERE user_id=?", (user_id,)).fetchone()
        return row[0]

def change_balance(user_id, amount):
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (user_id,))
        con.execute("UPDATE accounts SET balance = balance + ? WHERE user_id=?", (amount, user_id))

class BankBot(commands.Bot):
    async def setup_hook(self):
        setup_db()
        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()

intents = discord.Intents.default()
intents.members = True
bot = BankBot(command_prefix="!", intents=intents)

def admin_only(interaction: discord.Interaction):
    return interaction.user.guild_permissions.manage_guild

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")

@bot.tree.command(name="رصيدي", description="عرض رصيدك البنكي")
async def balance(interaction: discord.Interaction):
    await interaction.response.send_message(
        f"💳 رصيدك: **{get_balance(interaction.user.id):,}**", ephemeral=True
    )

@bot.tree.command(name="تحويل", description="تحويل مبلغ إلى عضو")
@app_commands.describe(العضو="الشخص المستلم", المبلغ="المبلغ المراد تحويله")
async def transfer(interaction: discord.Interaction, العضو: discord.Member, المبلغ: app_commands.Range[int, 1]):
    if العضو.bot or العضو.id == interaction.user.id:
        return await interaction.response.send_message("لا يمكنك التحويل لهذا العضو.", ephemeral=True)
    if get_balance(interaction.user.id) < المبلغ:
        return await interaction.response.send_message("رصيدك لا يكفي.", ephemeral=True)
    change_balance(interaction.user.id, -المبلغ)
    change_balance(العضو.id, المبلغ)
    await interaction.response.send_message(f"تم تحويل **{المبلغ:,}** إلى {العضو.mention}.")

@bot.tree.command(name="ايداع", description="إيداع مبلغ في حسابك")
@app_commands.describe(المبلغ="المبلغ المراد إيداعه")
async def deposit(interaction: discord.Interaction, المبلغ: app_commands.Range[int, 1]):
    await interaction.response.send_message("الرصيد البنكي هو رصيدك داخل البوت؛ لا يوجد رصيد نقدي منفصل للإيداع حالياً.", ephemeral=True)

@bot.tree.command(name="سحب", description="سحب مبلغ من حسابك")
@app_commands.describe(المبلغ="المبلغ المراد سحبه")
async def withdraw(interaction: discord.Interaction, المبلغ: app_commands.Range[int, 1]):
    if get_balance(interaction.user.id) < المبلغ:
        return await interaction.response.send_message("رصيدك لا يكفي.", ephemeral=True)
    change_balance(interaction.user.id, -المبلغ)
    await interaction.response.send_message(f"تم سحب **{المبلغ:,}**.")

@bot.tree.command(name="يومي", description="استلام المكافأة اليومية")
async def daily(interaction: discord.Interaction):
    from datetime import date
    today = date.today().isoformat()
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (interaction.user.id,))
        row = con.execute("SELECT last_daily FROM accounts WHERE user_id=?", (interaction.user.id,)).fetchone()
        if row[0] == today:
            return await interaction.response.send_message("استلمت مكافأتك اليومية بالفعل.", ephemeral=True)
        con.execute("UPDATE accounts SET balance=balance+?, last_daily=? WHERE user_id=?",
                    (DAILY_AMOUNT, today, interaction.user.id))
    await interaction.response.send_message(f"🎁 استلمت مكافأتك اليومية: **{DAILY_AMOUNT:,}**.")

@bot.tree.command(name="راتب", description="استلام الراتب الأسبوعي")
async def salary(interaction: discord.Interaction):
    from datetime import date, timedelta
    today = date.today()
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (interaction.user.id,))
        row = con.execute("SELECT last_salary FROM accounts WHERE user_id=?", (interaction.user.id,)).fetchone()
        if row[0]:
            last = date.fromisoformat(row[0])
            if today - last < timedelta(days=7):
                return await interaction.response.send_message("تقدر تستلم راتبك مرة كل 7 أيام.", ephemeral=True)
        con.execute("UPDATE accounts SET balance=balance+?, last_salary=? WHERE user_id=?",
                    (SALARY_AMOUNT, today.isoformat(), interaction.user.id))
    await interaction.response.send_message(f"💼 استلمت راتبك: **{SALARY_AMOUNT:,}**.")

@bot.tree.command(name="متجر", description="عرض المتجر")
async def shop(interaction: discord.Interaction):
    await interaction.response.send_message("🛒 المتجر\nلا توجد منتجات مضافة حالياً.")

@bot.tree.command(name="اضافة", description="إضافة رصيد لعضو (للإدارة)")
@app_commands.describe(العضو="العضو", المبلغ="المبلغ")
async def add(interaction: discord.Interaction, العضو: discord.Member, المبلغ: app_commands.Range[int, 1]):
    if not admin_only(interaction):
        return await interaction.response.send_message("هذا الأمر للإدارة فقط.", ephemeral=True)
    change_balance(العضو.id, المبلغ)
    await interaction.response.send_message(f"تمت إضافة **{المبلغ:,}** إلى {العضو.mention}.")

@bot.tree.command(name="خصم", description="خصم رصيد من عضو (للإدارة)")
@app_commands.describe(العضو="العضو", المبلغ="المبلغ")
async def remove(interaction: discord.Interaction, العضو: discord.Member, المبلغ: app_commands.Range[int, 1]):
    if not admin_only(interaction):
        return await interaction.response.send_message("هذا الأمر للإدارة فقط.", ephemeral=True)
    if get_balance(العضو.id) < المبلغ:
        return await interaction.response.send_message("رصيد العضو أقل من المبلغ.", ephemeral=True)
    change_balance(العضو.id, -المبلغ)
    await interaction.response.send_message(f"تم خصم **{المبلغ:,}** من {العضو.mention}.")

@bot.tree.command(name="تصفير", description="تصفير رصيد عضو (للإدارة)")
@app_commands.describe(العضو="العضو")
async def reset(interaction: discord.Interaction, العضو: discord.Member):
    if not admin_only(interaction):
        return await interaction.response.send_message("هذا الأمر للإدارة فقط.", ephemeral=True)
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (العضو.id,))
        con.execute("UPDATE accounts SET balance=0 WHERE user_id=?", (العضو.id,))
    await interaction.response.send_message(f"تم تصفير رصيد {العضو.mention}.")

@bot.tree.command(name="كشف", description="عرض رصيد عضو (للإدارة)")
@app_commands.describe(العضو="العضو")
async def statement(interaction: discord.Interaction, العضو: discord.Member):
    if not admin_only(interaction):
        return await interaction.response.send_message("هذا الأمر للإدارة فقط.", ephemeral=True)
    await interaction.response.send_message(f"رصيد {العضو.mention}: **{get_balance(العضو.id):,}**.")

@bot.tree.command(name="صرف_رواتب", description="صرف رواتب لجميع أعضاء رتبة معينة")
@app_commands.describe(الرتبة="الرتبة المستفيدة", المبلغ="مبلغ الراتب لكل عضو")
async def pay_role(interaction: discord.Interaction, الرتبة: discord.Role, المبلغ: app_commands.Range[int, 1]):
    if not admin_only(interaction):
        return await interaction.response.send_message("هذا الأمر للإدارة فقط.", ephemeral=True)

    if not interaction.guild:
        return await interaction.response.send_message("هذا الأمر يعمل داخل السيرفر فقط.", ephemeral=True)

    if الرتبة.is_default():
        return await interaction.response.send_message("لا يمكن صرف الرواتب لرتبة الجميع.", ephemeral=True)

    await interaction.response.defer()

    members = [
        member async for member in interaction.guild.fetch_members(limit=None)
        if الرتبة in member.roles and not member.bot
    ]

    if not members:
        return await interaction.followup.send("لا يوجد أعضاء يحملون هذه الرتبة.")

    with db() as con:
        for member in members:
            con.execute(
                "INSERT OR IGNORE INTO accounts(user_id) VALUES(?)",
                (member.id,)
            )
            con.execute(
                "UPDATE accounts SET balance = balance + ? WHERE user_id=?",
                (المبلغ, member.id)
            )

    total = المبلغ * len(members)

    await interaction.followup.send(
        f"💰 تم صرف الرواتب بنجاح!\n"
        f"🏷️ الرتبة: {الرتبة.mention}\n"
        f"👥 عدد المستفيدين: **{len(members)}**\n"
        f"💵 راتب الفرد: **{المبلغ:,}**\n"
        f"💳 إجمالي المصروف: **{total:,}**"
    )

if not TOKEN:
    raise RuntimeError("ضع DISCORD_TOKEN في متغيرات البيئة قبل تشغيل البوت.")
bot.run(TOKEN)
