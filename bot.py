import os
import sqlite3
from datetime import date, timedelta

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

# رتبة وزارة الداخلية المسموح لها بتحرير المخالفات
POLICE_ROLE_ID = 1575295440851570748

# قائمة المخالفات وأسعارها
FINES = [
    ("قطع الإشارة", 2500),
    ("تجاوز السرعة", 2000),
    ("عكس السير", 3500),
    ("التفحيط", 7500),
    ("القيادة بتهور", 5000),
    ("تجاوز خاطئ", 2500),
    ("عدم الوقوف عند STOP", 2000),
    ("الوقوف في مكان ممنوع", 1500),
    ("إغلاق الطريق", 3000),
    ("الهروب من الشرطة", 10000),
    ("عدم إفساح الطريق للطوارئ", 3500),
    ("القيادة بدون رخصة", 5000),
    ("عدم الالتزام بالمسارات", 2000),
    ("إزعاج المواطنين بالمركبة", 2500),
    ("القيادة عكس اتجاه الطريق السريع", 6000),
    ("لوحة غير واضحة", 2000),
    ("عدم وجود لوحة", 3500),
    ("لوحة مزورة", 10000),
    ("لوحة غير مطابقة للمركبة", 5000),
    ("تعديل غير مصرح للمركبة", 4000),
    ("استخدام مركبة غير مسجلة", 3000),
    ("إخفاء اللوحة", 5000),
    ("الوقوف بمركبة معطلة دون تنبيه", 1500),
]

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
        con.execute("""CREATE TABLE IF NOT EXISTS fines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            officer_id INTEGER NOT NULL,
            fine_name TEXT NOT NULL,
            amount INTEGER NOT NULL,
            image_url TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'unpaid',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            paid_at TEXT
        )""")

def get_balance(user_id):
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (user_id,))
        row = con.execute(
            "SELECT balance FROM accounts WHERE user_id=?", (user_id,)
        ).fetchone()
        return row[0]

def change_balance(user_id, amount):
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (user_id,))
        con.execute(
            "UPDATE accounts SET balance = balance + ? WHERE user_id=?",
            (amount, user_id)
        )

def admin_only(interaction: discord.Interaction):
    return interaction.user.guild_permissions.manage_guild

def is_police(member: discord.Member):
    return any(role.id == POLICE_ROLE_ID for role in member.roles)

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
intents.message_content = True
bot = BankBot(command_prefix=("!", "-"), intents=intents)

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")

# -------------------- أوامر البنك الحالية --------------------

@bot.tree.command(name="رصيدي", description="عرض رصيدك البنكي")
async def balance(interaction: discord.Interaction):
    await interaction.response.send_message(
        f"💳 رصيدك: **{get_balance(interaction.user.id):,}**",
        ephemeral=True
    )

@bot.tree.command(name="تحويل", description="تحويل مبلغ إلى عضو")
@app_commands.describe(العضو="الشخص المستلم", المبلغ="المبلغ المراد تحويله")
async def transfer(
    interaction: discord.Interaction,
    العضو: discord.Member,
    المبلغ: app_commands.Range[int, 1]
):
    if العضو.bot or العضو.id == interaction.user.id:
        return await interaction.response.send_message(
            "لا يمكنك التحويل لهذا العضو.", ephemeral=True
        )
    if get_balance(interaction.user.id) < المبلغ:
        return await interaction.response.send_message("رصيدك لا يكفي.", ephemeral=True)
    change_balance(interaction.user.id, -المبلغ)
    change_balance(العضو.id, المبلغ)
    await interaction.response.send_message(
        f"تم تحويل **{المبلغ:,}** إلى {العضو.mention}."
    )

@bot.tree.command(name="ايداع", description="إيداع مبلغ في حسابك")
@app_commands.describe(المبلغ="المبلغ المراد إيداعه")
async def deposit(interaction: discord.Interaction, المبلغ: app_commands.Range[int, 1]):
    await interaction.response.send_message(
        "الرصيد البنكي هو رصيدك داخل البوت؛ لا يوجد رصيد نقدي منفصل للإيداع حالياً.",
        ephemeral=True
    )

@bot.tree.command(name="سحب", description="سحب مبلغ من حسابك")
@app_commands.describe(المبلغ="المبلغ المراد سحبه")
async def withdraw(interaction: discord.Interaction, المبلغ: app_commands.Range[int, 1]):
    if get_balance(interaction.user.id) < المبلغ:
        return await interaction.response.send_message("رصيدك لا يكفي.", ephemeral=True)
    change_balance(interaction.user.id, -المبلغ)
    await interaction.response.send_message(f"تم سحب **{المبلغ:,}**.")

@bot.tree.command(name="يومي", description="استلام المكافأة اليومية")
async def daily(interaction: discord.Interaction):
    today = date.today().isoformat()
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (interaction.user.id,))
        row = con.execute(
            "SELECT last_daily FROM accounts WHERE user_id=?", (interaction.user.id,)
        ).fetchone()
        if row[0] == today:
            return await interaction.response.send_message(
                "استلمت مكافأتك اليومية بالفعل.", ephemeral=True
            )
        con.execute(
            "UPDATE accounts SET balance=balance+?, last_daily=? WHERE user_id=?",
            (DAILY_AMOUNT, today, interaction.user.id)
        )
    await interaction.response.send_message(
        f"🎁 استلمت مكافأتك اليومية: **{DAILY_AMOUNT:,}**."
    )

@bot.tree.command(name="راتب", description="استلام الراتب الأسبوعي")
async def salary(interaction: discord.Interaction):
    today = date.today()
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (interaction.user.id,))
        row = con.execute(
            "SELECT last_salary FROM accounts WHERE user_id=?", (interaction.user.id,)
        ).fetchone()
        if row[0]:
            last = date.fromisoformat(row[0])
            if today - last < timedelta(days=7):
                return await interaction.response.send_message(
                    "تقدر تستلم راتبك مرة كل 7 أيام.", ephemeral=True
                )
        con.execute(
            "UPDATE accounts SET balance=balance+?, last_salary=? WHERE user_id=?",
            (SALARY_AMOUNT, today.isoformat(), interaction.user.id)
        )
    await interaction.response.send_message(f"💼 استلمت راتبك: **{SALARY_AMOUNT:,}**.")

@bot.tree.command(name="متجر", description="عرض المتجر")
async def shop(interaction: discord.Interaction):
    await interaction.response.send_message("🛒 المتجر\nلا توجد منتجات مضافة حالياً.")

@bot.tree.command(name="اضافة", description="إضافة رصيد لعضو (للإدارة)")
@app_commands.describe(العضو="العضو", المبلغ="المبلغ")
async def add(
    interaction: discord.Interaction,
    العضو: discord.Member,
    المبلغ: app_commands.Range[int, 1]
):
    if not admin_only(interaction):
        return await interaction.response.send_message("هذا الأمر للإدارة فقط.", ephemeral=True)
    change_balance(العضو.id, المبلغ)
    await interaction.response.send_message(
        f"تمت إضافة **{المبلغ:,}** إلى {العضو.mention}."
    )

@bot.tree.command(name="خصم", description="خصم رصيد من عضو (للإدارة)")
@app_commands.describe(العضو="العضو", المبلغ="المبلغ")
async def remove(
    interaction: discord.Interaction,
    العضو: discord.Member,
    المبلغ: app_commands.Range[int, 1]
):
    if not admin_only(interaction):
        return await interaction.response.send_message("هذا الأمر للإدارة فقط.", ephemeral=True)
    if get_balance(العضو.id) < المبلغ:
        return await interaction.response.send_message(
            "رصيد العضو أقل من المبلغ.", ephemeral=True
        )
    change_balance(العضو.id, -المبلغ)
    await interaction.response.send_message(
        f"تم خصم **{المبلغ:,}** من {العضو.mention}."
    )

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
    await interaction.response.send_message(
        f"رصيد {العضو.mention}: **{get_balance(العضو.id):,}**."
    )

@bot.tree.command(name="صرف_رواتب", description="صرف رواتب لجميع أعضاء رتبة معينة")
@app_commands.describe(الرتبة="الرتبة المستفيدة", المبلغ="مبلغ الراتب لكل عضو")
async def pay_role(
    interaction: discord.Interaction,
    الرتبة: discord.Role,
    المبلغ: app_commands.Range[int, 1]
):
    if not admin_only(interaction):
        return await interaction.response.send_message("هذا الأمر للإدارة فقط.", ephemeral=True)
    if not interaction.guild:
        return await interaction.response.send_message(
            "هذا الأمر يعمل داخل السيرفر فقط.", ephemeral=True
        )
    if الرتبة.is_default():
        return await interaction.response.send_message(
            "لا يمكن صرف الرواتب لرتبة الجميع.", ephemeral=True
        )

    await interaction.response.defer()
    members = [
        member async for member in interaction.guild.fetch_members(limit=None)
        if الرتبة in member.roles and not member.bot
    ]
    if not members:
        return await interaction.followup.send("لا يوجد أعضاء يحملون هذه الرتبة.")

    with db() as con:
        for member in members:
            con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (member.id,))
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

# -------------------- نظام المخالفات --------------------

class FineSelect(discord.ui.Select):
    def __init__(self, target: discord.Member):
        self.target = target
        options = [
            discord.SelectOption(
                label=name[:100],
                description=f"الغرامة: {amount:,}".replace(",", " ")[:100],
                value=str(index)
            )
            for index, (name, amount) in enumerate(FINES)
        ]
        super().__init__(
            placeholder="اختر المخالفة وقيمتها",
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        if not isinstance(interaction.user, discord.Member) or not is_police(interaction.user):
            return await interaction.response.send_message(
                "هذا الإجراء مخصص لرتبة وزارة الداخلية فقط.", ephemeral=True
            )

        index = int(self.values[0])
        fine_name, amount = FINES[index]
        await interaction.response.send_message(
            f"تم اختيار **{fine_name}** بقيمة **{amount:,}**.\n"
            f"أرسل الآن صورة واضحة للمركبة في هذه القناة خلال 3 دقائق.",
            ephemeral=True
        )

        def check(message: discord.Message):
            return (
                message.author.id == interaction.user.id
                and message.channel.id == interaction.channel_id
                and len(message.attachments) > 0
                and any(
                    attachment.content_type
                    and attachment.content_type.startswith("image/")
                    for attachment in message.attachments
                )
            )

        try:
            photo_message = await bot.wait_for("message", check=check, timeout=180)
        except TimeoutError:
            return await interaction.followup.send(
                "انتهى الوقت. أعد الأمر إذا كنت تريد تحرير المخالفة.",
                ephemeral=True
            )

        image_url = next(
            attachment.url for attachment in photo_message.attachments
            if attachment.content_type and attachment.content_type.startswith("image/")
        )

        with db() as con:
            cursor = con.execute(
                """INSERT INTO fines
                (guild_id, user_id, officer_id, fine_name, amount, image_url)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    interaction.guild_id,
                    self.target.id,
                    interaction.user.id,
                    fine_name,
                    amount,
                    image_url
                )
            )
            fine_id = cursor.lastrowid

        embed = discord.Embed(
            title="🚔 تم تسجيل مخالفة مرورية",
            color=discord.Color.orange()
        )
        embed.add_field(name="المواطن", value=self.target.mention, inline=True)
        embed.add_field(name="العسكري", value=interaction.user.mention, inline=True)
        embed.add_field(name="المخالفة", value=fine_name, inline=False)
        embed.add_field(name="قيمة الغرامة", value=f"{amount:,}", inline=True)
        embed.add_field(name="رقم المخالفة", value=str(fine_id), inline=True)
        embed.add_field(name="الحالة", value="غير مسددة — لا يُخصم المبلغ تلقائياً", inline=False)
        embed.set_image(url=image_url)

        await interaction.channel.send(
            content=f"{self.target.mention} تم تسجيل مخالفة عليك.",
            embed=embed
        )
        try:
            await self.target.send(
                embed=embed,
                content="تم تسجيل مخالفة مرورية عليك. يمكنك سدادها باستخدام الأمر `-سداد`."
            )
        except discord.Forbidden:
            pass

        await interaction.followup.send(
            f"تم تسجيل المخالفة رقم **{fine_id}** بنجاح. لم يُخصم أي مبلغ.",
            ephemeral=True
        )

class FineView(discord.ui.View):
    def __init__(self, target: discord.Member):
        super().__init__(timeout=180)
        self.add_item(FineSelect(target))

@bot.command(name="مخالفة")
@commands.guild_only()
async def create_fine(ctx: commands.Context, member: discord.Member = None):
    if not isinstance(ctx.author, discord.Member) or not is_police(ctx.author):
        return await ctx.reply("هذا الأمر مخصص لرتبة وزارة الداخلية فقط.")
    if member is None:
        return await ctx.reply("استخدم الأمر بهذا الشكل: `-مخالفة @العضو`")
    if member.bot or member.id == ctx.author.id:
        return await ctx.reply("اختر عضواً آخر، ولا يمكن مخالفة البوتات.")
    await ctx.reply(
        f"اختر المخالفة المسجلة على {member.mention}:",
        view=FineView(member)
    )

class PayFineSelect(discord.ui.Select):
    def __init__(self, user_id: int, rows):
        self.user_id = user_id
        options = [
            discord.SelectOption(
                label=f"#{fine_id} - {fine_name}"[:100],
                description=f"{amount:,} — غير مسددة",
                value=str(fine_id)
            )
            for fine_id, fine_name, amount in rows[:25]
        ]
        super().__init__(
            placeholder="اختر المخالفة التي تريد سدادها",
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message(
                "هذه القائمة ليست لك.", ephemeral=True
            )

        fine_id = int(self.values[0])
        with db() as con:
            row = con.execute(
                """SELECT amount, fine_name, status FROM fines
                WHERE id=? AND user_id=? AND guild_id=?""",
                (fine_id, self.user_id, interaction.guild_id)
            ).fetchone()

            if not row or row[2] != "unpaid":
                return await interaction.response.send_message(
                    "هذه المخالفة غير موجودة أو سبق سدادها.", ephemeral=True
                )

            amount, fine_name, status = row
            con.execute(
                "INSERT OR IGNORE INTO accounts(user_id) VALUES(?)",
                (self.user_id,)
            )
            balance_row = con.execute(
                "SELECT balance FROM accounts WHERE user_id=?",
                (self.user_id,)
            ).fetchone()
            if balance_row[0] < amount:
                return await interaction.response.send_message(
                    f"رصيدك لا يكفي. قيمة المخالفة **{amount:,}** ورصيدك **{balance_row[0]:,}**.",
                    ephemeral=True
                )

            con.execute(
                "UPDATE accounts SET balance=balance-? WHERE user_id=?",
                (amount, self.user_id)
            )
            con.execute(
                "UPDATE fines SET status='paid', paid_at=CURRENT_TIMESTAMP WHERE id=?",
                (fine_id,)
            )

        await interaction.response.send_message(
            f"✅ تم سداد المخالفة رقم **{fine_id}** ({fine_name}) بمبلغ **{amount:,}**.\n"
            f"💳 رصيدك الحالي: **{get_balance(self.user_id):,}**",
            ephemeral=True
        )

class PayFineView(discord.ui.View):
    def __init__(self, user_id: int, rows):
        super().__init__(timeout=180)
        self.add_item(PayFineSelect(user_id, rows))

@bot.command(name="سداد")
@commands.guild_only()
async def pay_fine(ctx: commands.Context):
    with db() as con:
        rows = con.execute(
            """SELECT id, fine_name, amount FROM fines
            WHERE user_id=? AND guild_id=? AND status='unpaid'
            ORDER BY id DESC LIMIT 25""",
            (ctx.author.id, ctx.guild.id)
        ).fetchall()

    if not rows:
        return await ctx.reply("ليس لديك مخالفات غير مسددة. ✅")

    await ctx.reply(
        "اختر المخالفة التي تريد سدادها. لن يُخصم شيء إلا بعد اختيارك:",
        view=PayFineView(ctx.author.id, rows)
    )

@bot.command(name="مخالفاتي")
@commands.guild_only()
async def my_fines(ctx: commands.Context):
    with db() as con:
        rows = con.execute(
            """SELECT id, fine_name, amount, status, created_at FROM fines
            WHERE user_id=? AND guild_id=? ORDER BY id DESC LIMIT 15""",
            (ctx.author.id, ctx.guild.id)
        ).fetchall()

    if not rows:
        return await ctx.reply("ما عندك مخالفات مسجلة.")

    lines = []
    for fine_id, name, amount, status, created_at in rows:
        state = "مسددة" if status == "paid" else "غير مسددة"
        lines.append(f"`#{fine_id}` • {name} • **{amount:,}** • {state}")

    embed = discord.Embed(
        title="📋 سجل مخالفاتك",
        description="\n".join(lines),
        color=discord.Color.blurple()
    )
    await ctx.reply(embed=embed)

if not TOKEN:
    raise RuntimeError("ضع DISCORD_TOKEN في متغيرات البيئة قبل تشغيل البوت.")

bot.run(TOKEN)
