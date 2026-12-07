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

# ضع ID رتبة الشرطة هنا (الموجود عندك حالياً)
POLICE_ROLE_ID = 1575295440851570748

DB = "bank.sqlite3"

# عدّل أسماء المخالفات وأسعارها من هنا متى احتجت
FINE_TYPES = {
    "السرعة الزائدة": 1500,
    "قطع الإشارة": 2000,
    "القيادة المتهورة": 2500,
    "عدم الالتزام بالمسار": 750,
    "الوقوف الخاطئ": 500,
    "التفحيط": 5000,
    "إزعاج / استخدام المنبه": 500,
    "مخالفة أنظمة المرور": 1000,
}


def db():
    return sqlite3.connect(DB)


def setup_db():
    with db() as con:
        # جدول البنك الأصلي؛ لا نحذف ولا نصفر بيانات الحسابات
        con.execute("""CREATE TABLE IF NOT EXISTS accounts (
            user_id INTEGER PRIMARY KEY,
            balance INTEGER NOT NULL DEFAULT 0,
            last_daily TEXT,
            last_salary TEXT
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS bot_settings (key TEXT PRIMARY KEY, value INTEGER NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS fines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            officer_id INTEGER NOT NULL,
            fine_name TEXT NOT NULL,
            amount INTEGER NOT NULL,
            image_url TEXT NOT NULL,
            created_at TEXT NOT NULL,
            paid INTEGER NOT NULL DEFAULT 0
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


def admin_only(interaction: discord.Interaction):
    return interaction.user.guild_permissions.manage_guild


def is_police(member: discord.Member):
    return any(role.id == POLICE_ROLE_ID for role in member.roles)


def get_setting(key):
    with db() as con:
        row = con.execute("SELECT value FROM bot_settings WHERE key=?", (key,)).fetchone()
        return row[0] if row else None


def set_setting(key, value):
    with db() as con:
        con.execute(
            "INSERT INTO bot_settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value)
        )


async def require_channel(ctx, setting_key, label):
    channel_id = get_setting(setting_key)
    if channel_id is None:
        await ctx.reply(f"روم {label} ما تحدد. استخدم أمر التحديد داخل الروم أولاً.")
        return False
    if ctx.channel.id != channel_id:
        await ctx.reply(f"استخدم هذا الأمر في روم {label} المخصص.")
        return False
    return True


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")


# ---------------- البنك ----------------

@bot.tree.command(name="رصيدي", description="عرض رصيدك البنكي")
async def balance(interaction: discord.Interaction):
    await interaction.response.send_message(
        f"💳 رصيدك: **{get_balance(interaction.user.id):,}**", ephemeral=True
    )


@bot.tree.command(name="تحويل", description="تحويل مبلغ إلى عضو")
@app_commands.describe(العضو="الشخص المستلم", المبلغ="المبلغ المراد تحويله")
async def transfer(interaction: discord.Interaction, العضو: discord.Member,
                   المبلغ: app_commands.Range[int, 1]):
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
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)",
                    (interaction.user.id,))
        row = con.execute("SELECT last_daily FROM accounts WHERE user_id=?",
                          (interaction.user.id,)).fetchone()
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
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)",
                    (interaction.user.id,))
        row = con.execute("SELECT last_salary FROM accounts WHERE user_id=?",
                          (interaction.user.id,)).fetchone()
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
    await interaction.response.send_message(
        f"💼 استلمت راتبك: **{SALARY_AMOUNT:,}**."
    )


@bot.tree.command(name="متجر", description="عرض المتجر")
async def shop(interaction: discord.Interaction):
    await interaction.response.send_message("🛒 المتجر\nلا توجد منتجات مضافة حالياً.")


@bot.tree.command(name="اضافة", description="إضافة رصيد لعضو (للإدارة)")
@app_commands.describe(العضو="العضو", المبلغ="المبلغ")
async def add(interaction: discord.Interaction, العضو: discord.Member,
              المبلغ: app_commands.Range[int, 1]):
    if not admin_only(interaction):
        return await interaction.response.send_message("هذا الأمر للإدارة فقط.", ephemeral=True)
    change_balance(العضو.id, المبلغ)
    await interaction.response.send_message(
        f"تمت إضافة **{المبلغ:,}** إلى {العضو.mention}."
    )


@bot.tree.command(name="خصم", description="خصم رصيد من عضو (للإدارة)")
@app_commands.describe(العضو="العضو", المبلغ="المبلغ")
async def remove(interaction: discord.Interaction, العضو: discord.Member,
                 المبلغ: app_commands.Range[int, 1]):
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
async def pay_role(interaction: discord.Interaction, الرتبة: discord.Role,
                   المبلغ: app_commands.Range[int, 1]):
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
            con.execute("UPDATE accounts SET balance=balance+? WHERE user_id=?",
                        (المبلغ, member.id))
    total = المبلغ * len(members)
    await interaction.followup.send(
        f"💰 تم صرف الرواتب بنجاح!\n🏷️ الرتبة: {الرتبة.mention}\n"
        f"👥 عدد المستفيدين: **{len(members)}**\n"
        f"💵 راتب الفرد: **{المبلغ:,}**\n💳 إجمالي المصروف: **{total:,}**"
    )


# ---------------- نظام المخالفات ----------------

class FineSelect(discord.ui.Select):
    def __init__(self, target: discord.Member, officer: discord.Member):
        self.target = target
        self.officer = officer
        options = [
            discord.SelectOption(label=name, description=f"قيمة المخالفة: {amount:,}")
            for name, amount in FINE_TYPES.items()
        ]
        super().__init__(
            placeholder="اختر المخالفة...",
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.officer.id:
            return await interaction.response.send_message(
                "القائمة مخصصة للعسكري الذي بدأ إصدار المخالفة.", ephemeral=True
            )

        fine_name = self.values[0]
        amount = FINE_TYPES[fine_name]
        await interaction.response.edit_message(
            content=(
                f"تم اختيار **{fine_name}** بقيمة **{amount:,}**.\n"
                f"أرسل الآن صورة المركبة في هذه القناة خلال 120 ثانية."
            ),
            view=None
        )

        def check(message):
            return (
                message.author.id == self.officer.id
                and message.channel.id == interaction.channel_id
                and len(message.attachments) > 0
                and any(
                    a.content_type and a.content_type.startswith("image/")
                    for a in message.attachments
                )
            )

        try:
            image_message = await bot.wait_for("message", check=check, timeout=120)
        except TimeoutError:
            return await interaction.followup.send(
                "انتهى الوقت. أعد الأمر `-مخالفة` للمحاولة من جديد."
            )

        image_url = image_message.attachments[0].url
        with db() as con:
            con.execute(
                """INSERT INTO fines
                (user_id, officer_id, fine_name, amount, image_url, created_at)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (self.target.id, self.officer.id, fine_name, amount,
                 image_url, discord.utils.utcnow().isoformat())
            )

        embed = discord.Embed(
            title="🚨 تسجيل مخالفة مرورية",
            color=discord.Color.red()
        )
        embed.add_field(name="المخالف", value=self.target.mention, inline=True)
        embed.add_field(name="العسكري", value=self.officer.mention, inline=True)
        embed.add_field(name="المخالفة", value=fine_name, inline=False)
        embed.add_field(name="القيمة", value=f"{amount:,}", inline=True)
        embed.set_image(url=image_url)
        await interaction.followup.send(embed=embed)
        try:
            await self.target.send(
                f"🚨 تم تسجيل مخالفة عليك في السيرفر.\n"
                f"المخالفة: **{fine_name}**\nالقيمة: **{amount:,}**\n"
                "لم يتم خصم المبلغ تلقائياً؛ تقدر تسددها باستخدام `-سداد`."
            )
        except discord.Forbidden:
            pass


class FineView(discord.ui.View):
    def __init__(self, target: discord.Member, officer: discord.Member):
        super().__init__(timeout=120)
        self.add_item(FineSelect(target, officer))


@bot.command(name="مخالفة")
async def create_fine(ctx: commands.Context, member: discord.Member = None):
    if not ctx.guild:
        return
    if not isinstance(ctx.author, discord.Member) or not is_police(ctx.author):
        return await ctx.reply("هذا الأمر مخصص لرتبة الشرطة.")
    if not await require_channel(ctx, "fines_channel", "المخالفات"):
        return
    if member is None:
        return await ctx.reply("استخدم الأمر بهذا الشكل: `-مخالفة @العضو`")
    if member.bot or member.id == ctx.author.id:
        return await ctx.reply("ما تقدر تسجل مخالفة على هذا العضو.")
    await ctx.send(
        f"اختر نوع المخالفة للعضو {member.mention}:",
        view=FineView(member, ctx.author)
    )


@bot.command(name="مخالفاتي")
async def my_fines(ctx: commands.Context):
    with db() as con:
        rows = con.execute(
            """SELECT id, fine_name, amount, created_at, paid FROM fines
            WHERE user_id=? ORDER BY id DESC LIMIT 15""",
            (ctx.author.id,)
        ).fetchall()
    if not rows:
        return await ctx.reply("ما عندك مخالفات مسجلة.")
    lines = []
    for fine_id, name, amount, created_at, paid in rows:
        status = "مسددة" if paid else "غير مسددة"
        lines.append(f"`#{fine_id}` — {name} — {amount:,} — {status}")
    await ctx.reply("📋 **سجل مخالفاتك**\n" + "\n".join(lines))


class PayFineSelect(discord.ui.Select):
    def __init__(self, rows):
        self.rows = rows
        options = [
            discord.SelectOption(
                label=f"#{row[0]} - {row[1]}",
                description=f"المبلغ: {row[2]:,}",
                value=str(row[0])
            )
            for row in rows[:25]
        ]
        super().__init__(placeholder="اختر المخالفة التي تريد سدادها...",
                         min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        fine_id = int(self.values[0])
        with db() as con:
            row = con.execute(
                "SELECT amount, fine_name, paid FROM fines WHERE id=? AND user_id=?",
                (fine_id, interaction.user.id)
            ).fetchone()
            if not row or row[2]:
                return await interaction.response.send_message(
                    "هذه المخالفة غير متاحة أو تم سدادها.", ephemeral=True
                )
            amount, name, _ = row
            if get_balance(interaction.user.id) < amount:
                return await interaction.response.send_message(
                    f"رصيدك لا يكفي. قيمة المخالفة **{amount:,}**.",
                    ephemeral=True
                )
            con.execute("UPDATE accounts SET balance=balance-? WHERE user_id=?",
                        (amount, interaction.user.id))
            con.execute("UPDATE fines SET paid=1 WHERE id=?", (fine_id,))
        await interaction.response.edit_message(
            content=f"✅ تم سداد مخالفة **{name}** بقيمة **{amount:,}**.",
            view=None
        )


class PayFineView(discord.ui.View):
    def __init__(self, rows):
        super().__init__(timeout=120)
        self.add_item(PayFineSelect(rows))


@bot.command(name="سداد", aliases=["تسديد"])
async def pay_fine(ctx: commands.Context):
    if not await require_channel(ctx, "payment_channel", "تسديد المخالفات"):
        return
    with db() as con:
        rows = con.execute(
            """SELECT id, fine_name, amount FROM fines
            WHERE user_id=? AND paid=0 ORDER BY id DESC LIMIT 25""",
            (ctx.author.id,)
        ).fetchall()
    if not rows:
        return await ctx.reply("ما عندك مخالفات غير مسددة.")
    await ctx.send("اختر المخالفة التي تريد سدادها:", view=PayFineView(rows))



# ---------------- إعداد رومات النظام ----------------

@bot.command(name="تحديد_روم_المخالفات")
@commands.has_permissions(manage_guild=True)
async def set_fines_channel(ctx):
    set_setting("fines_channel", ctx.channel.id)
    await ctx.reply(f"تم تحديد هذا الروم للمخالفات: {ctx.channel.mention}")


@bot.command(name="تحديد_روم_التسديد")
@commands.has_permissions(manage_guild=True)
async def set_payment_channel(ctx):
    set_setting("payment_channel", ctx.channel.id)
    await ctx.reply(f"تم تحديد هذا الروم لتسديد المخالفات: {ctx.channel.mention}")


@bot.command(name="الرومات")
@commands.has_permissions(manage_guild=True)
async def show_fine_channels(ctx):
    fines_id = get_setting("fines_channel")
    payment_id = get_setting("payment_channel")
    fines_text = f"<#{fines_id}>" if fines_id else "غير محدد"
    payment_text = f"<#{payment_id}>" if payment_id else "غير محدد"
    await ctx.reply(f"🚔 روم المخالفات: {fines_text}\n💳 روم التسديد: {payment_text}")


# ---------------- أوامر البنك بالشرطة - ----------------

@bot.command(name="رصيدي")
async def prefix_balance(ctx):
    amount = get_balance(ctx.author.id)
    embed = discord.Embed(title="💳 المحفظة البنكية", color=discord.Color.green())
    embed.set_author(name=ctx.author.display_name, icon_url=ctx.author.display_avatar.url)
    embed.add_field(name="الرصيد المتوفر", value=f"**{amount:,} ريال**", inline=False)
    embed.set_footer(text="نظام البنك • SF")
    await ctx.reply(embed=embed)


@bot.command(name="تحويل")
async def prefix_transfer(ctx, member: discord.Member = None, amount: int = None):
    if member is None or amount is None or amount <= 0:
        return await ctx.reply("الاستخدام: `-تحويل @العضو المبلغ`")
    if member.bot or member.id == ctx.author.id:
        return await ctx.reply("ما تقدر تحول لهذا العضو.")
    if get_balance(ctx.author.id) < amount:
        return await ctx.reply("رصيدك ما يكفي.")
    change_balance(ctx.author.id, -amount)
    change_balance(member.id, amount)
    await ctx.reply(f"✅ تم تحويل **{amount:,} ريال** إلى {member.mention}.")


@bot.command(name="ايداع", aliases=["إيداع"])
async def prefix_deposit(ctx, amount: int = None):
    await ctx.reply("الرصيد البنكي هو رصيدك داخل البوت؛ ما فيه رصيد نقدي منفصل للإيداع حالياً.")


@bot.command(name="سحب")
async def prefix_withdraw(ctx, amount: int = None):
    if amount is None or amount <= 0:
        return await ctx.reply("الاستخدام: `-سحب المبلغ`")
    if get_balance(ctx.author.id) < amount:
        return await ctx.reply("رصيدك ما يكفي.")
    change_balance(ctx.author.id, -amount)
    await ctx.reply(f"تم سحب **{amount:,} ريال**.")


@bot.command(name="يومي")
async def prefix_daily(ctx):
    today = date.today().isoformat()
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (ctx.author.id,))
        row = con.execute("SELECT last_daily FROM accounts WHERE user_id=?", (ctx.author.id,)).fetchone()
        if row[0] == today:
            return await ctx.reply("استلمت مكافأتك اليومية بالفعل.")
        con.execute("UPDATE accounts SET balance=balance+?, last_daily=? WHERE user_id=?",
                    (DAILY_AMOUNT, today, ctx.author.id))
    await ctx.reply(f"🎁 استلمت مكافأتك اليومية: **{DAILY_AMOUNT:,} ريال**.")


@bot.command(name="راتب")
async def prefix_salary(ctx):
    today = date.today()
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (ctx.author.id,))
        row = con.execute("SELECT last_salary FROM accounts WHERE user_id=?", (ctx.author.id,)).fetchone()
        if row[0]:
            last = date.fromisoformat(row[0])
            if today - last < timedelta(days=7):
                return await ctx.reply("تقدر تستلم راتبك مرة كل 7 أيام.")
        con.execute("UPDATE accounts SET balance=balance+?, last_salary=? WHERE user_id=?",
                    (SALARY_AMOUNT, today.isoformat(), ctx.author.id))
    await ctx.reply(f"💼 استلمت راتبك: **{SALARY_AMOUNT:,} ريال**.")


@bot.command(name="متجر")
async def prefix_shop(ctx):
    await ctx.reply("🛒 **المتجر**\nلا توجد منتجات مضافة حالياً.")


@bot.command(name="اضافة")
async def prefix_add(ctx, member: discord.Member = None, amount: int = None):
    if not ctx.author.guild_permissions.manage_guild:
        return await ctx.reply("هذا الأمر للإدارة فقط.")
    if member is None or amount is None or amount <= 0:
        return await ctx.reply("الاستخدام: `-اضافة @العضو المبلغ`")
    change_balance(member.id, amount)
    await ctx.reply(f"تمت إضافة **{amount:,} ريال** إلى {member.mention}.")


@bot.command(name="خصم")
async def prefix_remove(ctx, member: discord.Member = None, amount: int = None):
    if not ctx.author.guild_permissions.manage_guild:
        return await ctx.reply("هذا الأمر للإدارة فقط.")
    if member is None or amount is None or amount <= 0:
        return await ctx.reply("الاستخدام: `-خصم @العضو المبلغ`")
    if get_balance(member.id) < amount:
        return await ctx.reply("رصيد العضو أقل من المبلغ.")
    change_balance(member.id, -amount)
    await ctx.reply(f"تم خصم **{amount:,} ريال** من {member.mention}.")


@bot.command(name="تصفير")
async def prefix_reset(ctx, member: discord.Member = None):
    if not ctx.author.guild_permissions.manage_guild:
        return await ctx.reply("هذا الأمر للإدارة فقط.")
    if member is None:
        return await ctx.reply("الاستخدام: `-تصفير @العضو`")
    with db() as con:
        con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (member.id,))
        con.execute("UPDATE accounts SET balance=0 WHERE user_id=?", (member.id,))
    await ctx.reply(f"تم تصفير رصيد {member.mention}.")


@bot.command(name="كشف")
async def prefix_statement(ctx, member: discord.Member = None):
    if not ctx.author.guild_permissions.manage_guild:
        return await ctx.reply("هذا الأمر للإدارة فقط.")
    if member is None:
        return await ctx.reply("الاستخدام: `-كشف @العضو`")
    await ctx.reply(f"رصيد {member.mention}: **{get_balance(member.id):,} ريال**.")


@bot.command(name="صرف_رواتب")
async def prefix_pay_role(ctx, role: discord.Role = None, amount: int = None):
    if not ctx.author.guild_permissions.manage_guild:
        return await ctx.reply("هذا الأمر للإدارة فقط.")
    if role is None or amount is None or amount <= 0:
        return await ctx.reply("الاستخدام: `-صرف_رواتب @الرتبة المبلغ`")
    if role.is_default():
        return await ctx.reply("ما تقدر تصرف رواتب لرتبة الجميع.")
    members = [m for m in ctx.guild.members if role in m.roles and not m.bot]
    if not members:
        return await ctx.reply("ما فيه أعضاء يحملون هذي الرتبة.")
    with db() as con:
        for member in members:
            con.execute("INSERT OR IGNORE INTO accounts(user_id) VALUES(?)", (member.id,))
            con.execute("UPDATE accounts SET balance=balance+? WHERE user_id=?", (amount, member.id))
    await ctx.reply(f"💰 تم صرف **{amount:,} ريال** لـ **{len(members)}** عضو.")


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        return await ctx.reply("ما عندك صلاحية استخدام الأمر.")
    if isinstance(error, commands.BadArgument):
        return await ctx.reply("تأكد من المنشن والمبلغ المكتوب.")
    if isinstance(error, commands.CommandNotFound):
        return
    raise error


if not TOKEN:
    raise RuntimeError("ضع DISCORD_TOKEN في متغيرات البيئة قبل تشغيل البوت.")

bot.run(TOKEN)
