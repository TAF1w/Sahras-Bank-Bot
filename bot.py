import os
import sqlite3
import asyncio
from datetime import date, timedelta

import discord
from discord.ext import commands
from discord import app_commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
DAILY_AMOUNT = int(os.getenv("DAILY_AMOUNT", "500"))
SALARY_AMOUNT = int(os.getenv("SALARY_AMOUNT", "1500"))
CURRENCY = os.getenv("CURRENCY", "ريال")

POLICE_ROLE_ID = 1575295440851570748
DB = "bank.sqlite3"

FINE_TYPES = {
    "السرعة الزائدة": 500,
    "تجاوز الإشارة الحمراء": 750,
    "عدم التوقف عند علامة STOP": 500,
    "القيادة المتهورة": 1000,
    "القيادة عكس السير": 1000,
    "التفحيط دون سبب RP": 750,
    "السباق غير المصرح به": 1500,
    "القيادة في مسار خاطئ": 500,
    "التجاوز غير الآمن": 500,
    "الانعطاف أو الدوران غير النظامي": 300,
    "عدم إعطاء أولوية المرور": 500,
    "مغادرة موقع الحادث": 1000,
    "عدم الالتزام بتعليمات رجل المرور": 750,
    "الوقوف أو تعطيل حركة المرور": 300,
    "فك لوحة المركبة": 1000,
}


# ==================== قاعدة البيانات ====================

def db():
    con = sqlite3.connect(DB, timeout=20)
    con.row_factory = sqlite3.Row
    return con


def setup_db():
    with db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                user_id INTEGER PRIMARY KEY,
                balance INTEGER NOT NULL DEFAULT 0,
                last_daily TEXT,
                last_salary TEXT,
                frozen INTEGER NOT NULL DEFAULT 0
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS bot_settings (
                key TEXT PRIMARY KEY,
                value INTEGER NOT NULL
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS fines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                officer_id INTEGER NOT NULL,
                fine_name TEXT NOT NULL,
                amount INTEGER NOT NULL,
                image_url TEXT NOT NULL,
                created_at TEXT NOT NULL,
                paid INTEGER NOT NULL DEFAULT 0,
                waived INTEGER NOT NULL DEFAULT 0
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                price INTEGER NOT NULL CHECK(price > 0),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS appeals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fine_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                reviewer_id INTEGER,
                response TEXT,
                created_at TEXT NOT NULL,
                reviewed_at TEXT
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS financial_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                actor_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                amount INTEGER NOT NULL,
                details TEXT,
                created_at TEXT NOT NULL
            )
        """)

        account_columns = {
            row["name"] for row in con.execute("PRAGMA table_info(accounts)")
        }

        fine_columns = {
            row["name"] for row in con.execute("PRAGMA table_info(fines)")
        }

        if "frozen" not in account_columns:
            con.execute("""
                ALTER TABLE accounts
                ADD COLUMN frozen INTEGER NOT NULL DEFAULT 0
            """)

        if "waived" not in fine_columns:
            con.execute("""
                ALTER TABLE fines
                ADD COLUMN waived INTEGER NOT NULL DEFAULT 0
            """)


def ensure_account(con, user_id):
    con.execute(
        "INSERT OR IGNORE INTO accounts(user_id) VALUES(?)",
        (user_id,)
    )


def get_balance(user_id):
    with db() as con:
        ensure_account(con, user_id)
        row = con.execute(
            "SELECT balance FROM accounts WHERE user_id=?",
            (user_id,)
        ).fetchone()
        return row["balance"]


def is_frozen(user_id, con=None):
    if con is not None:
        ensure_account(con, user_id)
        row = con.execute(
            "SELECT frozen FROM accounts WHERE user_id=?",
            (user_id,)
        ).fetchone()
        return bool(row["frozen"])

    with db() as connection:
        ensure_account(connection, user_id)
        row = connection.execute(
            "SELECT frozen FROM accounts WHERE user_id=?",
            (user_id,)
        ).fetchone()
        return bool(row["frozen"])


def log_finance(con, user_id, actor_id, action, amount, details=""):
    con.execute("""
        INSERT INTO financial_logs(
            user_id, actor_id, action, amount, details, created_at
        )
        VALUES(?,?,?,?,?,?)
    """, (
        user_id,
        actor_id,
        action,
        amount,
        details,
        discord.utils.utcnow().isoformat()
    ))


def is_admin(member):
    return (
        isinstance(member, discord.Member)
        and member.guild_permissions.manage_guild
    )


def is_police(member):
    return (
        isinstance(member, discord.Member)
        and any(role.id == POLICE_ROLE_ID for role in member.roles)
    )


def staff_check(member):
    return is_admin(member) or is_police(member)


def get_setting(key):
    with db() as con:
        row = con.execute(
            "SELECT value FROM bot_settings WHERE key=?",
            (key,)
        ).fetchone()
        return row["value"] if row else None


def set_setting(key, value):
    with db() as con:
        con.execute("""
            INSERT INTO bot_settings(key,value)
            VALUES(?,?)
            ON CONFLICT(key)
            DO UPDATE SET value=excluded.value
        """, (key, value))


def money(amount):
    return f"{amount:,} {CURRENCY}"


# ==================== تشغيل البوت ====================

intents = discord.Intents.default()
intents.members = True
intents.message_content = True


class SFBot(commands.Bot):

    async def setup_hook(self):
        # حذف أوامر السلاش العالمية القديمة
        self.tree.clear_commands(guild=None)

        try:
            await self.tree.sync()
            print("تم حذف أوامر السلاش العالمية القديمة.")
        except discord.HTTPException as error:
            print(f"تعذر حذف أوامر السلاش العالمية: {error}")


bot = SFBot(
    command_prefix="-",
    intents=intents,
    help_command=None
)


@bot.event
async def on_ready():
    setup_db()

    print(f"تم تشغيل البوت: {bot.user}")
    print("البادئة الحالية: -")
    print("نظام الأوامر: Prefix فقط")

    # حذف أوامر السلاش القديمة المسجلة على السيرفرات
    for guild in bot.guilds:
        try:
            bot.tree.clear_commands(guild=discord.Object(id=guild.id))
            await bot.tree.sync(guild=discord.Object(id=guild.id))
            print(f"تم حذف أوامر السلاش القديمة من: {guild.name}")
        except discord.HTTPException as error:
            print(f"تعذر حذف أوامر السلاش من {guild.name}: {error}")


@bot.event
async def on_message(message):
    if message.author.bot:
        return

    print(
        f"رسالة وصلت من {message.author} "
        f"في {message.channel}: {message.content}"
    )

    await bot.process_commands(message)


@bot.event
async def on_command_error(ctx, error):

    if isinstance(error, commands.CommandNotFound):
        return

    if isinstance(error, commands.MissingPermissions):
        return await ctx.reply("ما عندك صلاحية استخدام الأمر.")

    if isinstance(error, commands.BadArgument):
        return await ctx.reply("تأكد من المنشن أو البيانات المكتوبة.")

    if isinstance(error, commands.MissingRequiredArgument):
        return await ctx.reply("ناقص بيانات للأمر. تأكد من طريقة الاستخدام.")

    if isinstance(error, commands.CommandOnCooldown):
        return await ctx.reply("انتظر قليلًا ثم حاول مرة ثانية.")

    print(f"Command error: {repr(error)}")

    try:
        await ctx.reply("حدث خطأ أثناء تنفيذ الأمر.")
    except discord.HTTPException:
        pass


# ==================== البنك ====================

@bot.command(name="رصيدي")
async def prefix_balance(ctx):
    amount = get_balance(ctx.author.id)

    status = (
        "\n🔒 **الحساب مجمّد**"
        if is_frozen(ctx.author.id)
        else ""
    )

    embed = discord.Embed(
        title="💳 المحفظة البنكية",
        color=discord.Color.green()
    )

    embed.set_author(
        name=ctx.author.display_name,
        icon_url=ctx.author.display_avatar.url
    )

    embed.add_field(
        name="الرصيد الحالي",
        value=f"**{money(amount)}**{status}",
        inline=False
    )

    embed.set_footer(text="نظام البنك • SF")

    await ctx.reply(embed=embed)


@bot.command(name="تحويل")
async def prefix_transfer(ctx, member: discord.Member = None, amount: int = None):

    if member is None or amount is None or amount <= 0:
        return await ctx.reply("الاستخدام: `-تحويل @العضو المبلغ`")

    if member.bot or member.id == ctx.author.id:
        return await ctx.reply("ما تقدر تحول لهذا العضو.")

    with db() as con:
        ensure_account(con, ctx.author.id)
        ensure_account(con, member.id)

        sender = con.execute(
            "SELECT balance,frozen FROM accounts WHERE user_id=?",
            (ctx.author.id,)
        ).fetchone()

        receiver = con.execute(
            "SELECT frozen FROM accounts WHERE user_id=?",
            (member.id,)
        ).fetchone()

        if sender["frozen"] or receiver["frozen"]:
            return await ctx.reply("لا يمكن التحويل؛ أحد الحسابين مجمّد.")

        if sender["balance"] < amount:
            return await ctx.reply("رصيدك ما يكفي.")

        cur = con.execute("""
            UPDATE accounts
            SET balance=balance-?
            WHERE user_id=? AND balance>=?
        """, (amount, ctx.author.id, amount))

        if cur.rowcount != 1:
            return await ctx.reply("تعذر تنفيذ التحويل.")

        con.execute(
            "UPDATE accounts SET balance=balance+? WHERE user_id=?",
            (amount, member.id)
        )

        log_finance(
            con, ctx.author.id, ctx.author.id,
            "تحويل صادر", -amount, f"إلى {member.id}"
        )

        log_finance(
            con, member.id, ctx.author.id,
            "تحويل وارد", amount, f"من {ctx.author.id}"
        )

    await ctx.reply(
        f"✅ تم تحويل **{money(amount)}** إلى {member.mention}."
    )


@bot.command(name="ايداع", aliases=["إيداع"])
async def prefix_deposit(ctx, amount: int = None):
    await ctx.reply(
        "الرصيد البنكي هو رصيدك داخل البوت؛ "
        "ما فيه رصيد نقدي منفصل للإيداع حاليًا."
    )


@bot.command(name="سحب")
async def prefix_withdraw(ctx, amount: int = None):

    if amount is None or amount <= 0:
        return await ctx.reply("الاستخدام: `-سحب المبلغ`")

    with db() as con:
        ensure_account(con, ctx.author.id)

        row = con.execute(
            "SELECT balance,frozen FROM accounts WHERE user_id=?",
            (ctx.author.id,)
        ).fetchone()

        if row["frozen"]:
            return await ctx.reply("حسابك مجمّد ولا يمكنك السحب.")

        if row["balance"] < amount:
            return await ctx.reply("رصيدك ما يكفي.")

        con.execute("""
            UPDATE accounts
            SET balance=balance-?
            WHERE user_id=? AND balance>=?
        """, (amount, ctx.author.id, amount))

        log_finance(
            con, ctx.author.id, ctx.author.id,
            "سحب", -amount, "سحب من رصيد البوت"
        )

    await ctx.reply(
        f"تم سحب **{money(amount)}** من رصيدك البنكي داخل البوت."
    )


@bot.command(name="يومي")
async def prefix_daily(ctx):
    today = date.today().isoformat()

    with db() as con:
        ensure_account(con, ctx.author.id)

        row = con.execute(
            "SELECT last_daily,frozen FROM accounts WHERE user_id=?",
            (ctx.author.id,)
        ).fetchone()

        if row["frozen"]:
            return await ctx.reply("حسابك مجمّد ولا يمكنك استلام المكافآت.")

        if row["last_daily"] == today:
            return await ctx.reply("استلمت مكافأتك اليومية بالفعل.")

        con.execute("""
            UPDATE accounts
            SET balance=balance+?,last_daily=?
            WHERE user_id=?
        """, (DAILY_AMOUNT, today, ctx.author.id))

        log_finance(
            con, ctx.author.id, ctx.author.id,
            "مكافأة يومية", DAILY_AMOUNT
        )

    await ctx.reply(
        f"🎁 استلمت مكافأتك اليومية: **{money(DAILY_AMOUNT)}**."
    )


@bot.command(name="راتب")
async def prefix_salary(ctx):
    today = date.today()

    with db() as con:
        ensure_account(con, ctx.author.id)

        row = con.execute(
            "SELECT last_salary,frozen FROM accounts WHERE user_id=?",
            (ctx.author.id,)
        ).fetchone()

        if row["frozen"]:
            return await ctx.reply("حسابك مجمّد ولا يمكنك استلام الراتب.")

        if (
            row["last_salary"]
            and today - date.fromisoformat(row["last_salary"])
            < timedelta(days=7)
        ):
            return await ctx.reply("تقدر تستلم راتبك مرة كل 7 أيام.")

        con.execute("""
            UPDATE accounts
            SET balance=balance+?,last_salary=?
            WHERE user_id=?
        """, (SALARY_AMOUNT, today.isoformat(), ctx.author.id))

        log_finance(
            con, ctx.author.id, ctx.author.id,
            "راتب أسبوعي", SALARY_AMOUNT
        )

    await ctx.reply(f"💼 استلمت راتبك: **{money(SALARY_AMOUNT)}**.")


@bot.command(name="اضافة")
async def prefix_add(ctx, member: discord.Member = None, amount: int = None):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    if member is None or amount is None or amount <= 0:
        return await ctx.reply("الاستخدام: `-اضافة @العضو المبلغ`")

    with db() as con:
        ensure_account(con, member.id)

        con.execute(
            "UPDATE accounts SET balance=balance+? WHERE user_id=?",
            (amount, member.id)
        )

        log_finance(
            con, member.id, ctx.author.id,
            "إضافة رصيد إدارية", amount
        )

    await ctx.reply(
        f"تمت إضافة **{money(amount)}** إلى {member.mention}."
    )


@bot.command(name="خصم")
async def prefix_remove(ctx, member: discord.Member = None, amount: int = None):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    if member is None or amount is None or amount <= 0:
        return await ctx.reply("الاستخدام: `-خصم @العضو المبلغ`")

    with db() as con:
        ensure_account(con, member.id)

        row = con.execute(
            "SELECT balance FROM accounts WHERE user_id=?",
            (member.id,)
        ).fetchone()

        if row["balance"] < amount:
            return await ctx.reply("رصيد العضو أقل من المبلغ.")

        con.execute(
            "UPDATE accounts SET balance=balance-? WHERE user_id=?",
            (amount, member.id)
        )

        log_finance(
            con, member.id, ctx.author.id,
            "خصم إداري", -amount
        )

    await ctx.reply(
        f"تم خصم **{money(amount)}** من {member.mention}."
    )


@bot.command(name="تصفير")
async def prefix_reset(ctx, member: discord.Member = None):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    if member is None:
        return await ctx.reply("الاستخدام: `-تصفير @العضو`")

    with db() as con:
        ensure_account(con, member.id)

        old = con.execute(
            "SELECT balance FROM accounts WHERE user_id=?",
            (member.id,)
        ).fetchone()["balance"]

        con.execute(
            "UPDATE accounts SET balance=0 WHERE user_id=?",
            (member.id,)
        )

        log_finance(
            con, member.id, ctx.author.id,
            "تصفير الرصيد", -old
        )

    await ctx.reply(f"تم تصفير رصيد {member.mention}.")


@bot.command(name="كشف")
async def prefix_statement(ctx, member: discord.Member = None):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    if member is None:
        return await ctx.reply("الاستخدام: `-كشف @العضو`")

    await ctx.reply(
        f"رصيد {member.mention}: **{money(get_balance(member.id))}**."
    )


@bot.command(name="صرف_رواتب")
async def prefix_pay_role(ctx, role: discord.Role = None, amount: int = None):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    if role is None or amount is None or amount <= 0:
        return await ctx.reply("الاستخدام: `-صرف_رواتب @الرتبة المبلغ`")

    if role.is_default():
        return await ctx.reply("ما تقدر تصرف رواتب لرتبة الجميع.")

    members = [
        member for member in ctx.guild.members
        if role in member.roles and not member.bot
    ]

    if not members:
        return await ctx.reply("ما فيه أعضاء يحملون هذي الرتبة.")

    with db() as con:
        for member in members:
            ensure_account(con, member.id)

            con.execute(
                "UPDATE accounts SET balance=balance+? WHERE user_id=?",
                (amount, member.id)
            )

            log_finance(
                con, member.id, ctx.author.id,
                "راتب جماعي", amount, f"الرتبة: {role.name}"
            )

    await ctx.reply(
        f"💰 تم صرف **{money(amount)}** لـ **{len(members)}** عضو."
    )


# ==================== المتجر ====================

@bot.command(name="اضافة_منتج")
async def add_product(ctx, *, details: str = ""):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    if "|" not in details:
        return await ctx.reply(
            "الاستخدام: `-اضافة_منتج اسم المنتج | السعر`"
        )

    name, price_text = [
        part.strip() for part in details.rsplit("|", 1)
    ]

    try:
        price = int(price_text)
    except ValueError:
        return await ctx.reply("السعر لازم يكون رقم صحيح.")

    if not name or len(name) > 90 or price <= 0:
        return await ctx.reply("تأكد من اسم المنتج والسعر.")

    try:
        with db() as con:
            con.execute(
                "INSERT INTO products(name,price) VALUES(?,?)",
                (name, price)
            )
    except sqlite3.IntegrityError:
        return await ctx.reply("هذا المنتج موجود مسبقًا.")

    await ctx.reply(
        f"✅ تمت إضافة **{name}** بسعر **{money(price)}**."
    )


@bot.command(name="حذف_منتج")
async def delete_product(ctx, *, name: str = ""):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    if not name.strip():
        return await ctx.reply("الاستخدام: `-حذف_منتج اسم المنتج`")

    with db() as con:
        cur = con.execute(
            "DELETE FROM products WHERE name=? COLLATE NOCASE",
            (name.strip(),)
        )

    if cur.rowcount == 0:
        return await ctx.reply("ما لقيت منتج بهذا الاسم.")

    await ctx.reply(f"🗑️ تم حذف المنتج **{name.strip()}**.")


@bot.command(name="متجر")
async def prefix_shop(ctx):

    with db() as con:
        rows = con.execute(
            "SELECT id,name,price FROM products ORDER BY id"
        ).fetchall()

    if not rows:
        return await ctx.reply("🛒 المتجر فارغ حاليًا.")

    embed = discord.Embed(
        title="🛒 متجر SF",
        description="استخدم `-شراء اسم المنتج` للشراء.",
        color=discord.Color.gold()
    )

    for row in rows[:25]:
        embed.add_field(
            name=f"#{row['id']} • {row['name']}",
            value=f"السعر: **{money(row['price'])}**",
            inline=False
        )

    await ctx.reply(embed=embed)


@bot.command(name="شراء")
async def buy_product(ctx, *, name: str = ""):

    if not name.strip():
        return await ctx.reply("الاستخدام: `-شراء اسم المنتج`")

    with db() as con:
        product = con.execute(
            "SELECT id,name,price FROM products WHERE name=? COLLATE NOCASE",
            (name.strip(),)
        ).fetchone()

        if not product:
            return await ctx.reply("المنتج غير موجود. استخدم `-متجر`.")

        ensure_account(con, ctx.author.id)

        account = con.execute(
            "SELECT balance,frozen FROM accounts WHERE user_id=?",
            (ctx.author.id,)
        ).fetchone()

        if account["frozen"]:
            return await ctx.reply("حسابك مجمّد ولا يمكنك الشراء.")

        if account["balance"] < product["price"]:
            return await ctx.reply(
                f"رصيدك ما يكفي. السعر **{money(product['price'])}** "
                f"ورصيدك **{money(account['balance'])}**."
            )

        cur = con.execute("""
            UPDATE accounts
            SET balance=balance-?
            WHERE user_id=? AND balance>=?
        """, (
            product["price"],
            ctx.author.id,
            product["price"]
        ))

        if cur.rowcount != 1:
            return await ctx.reply("تعذر إتمام عملية الشراء.")

        log_finance(
            con, ctx.author.id, ctx.author.id,
            "شراء من المتجر", -product["price"], product["name"]
        )

        remaining = account["balance"] - product["price"]

    await ctx.reply(
        f"🎉 تم شراء **{product['name']}** بنجاح!\n"
        f"💵 السعر: **{money(product['price'])}**\n"
        f"💳 رصيدك المتبقي: **{money(remaining)}**"
    )


# ==================== نظام المخالفات ====================

class FineSelect(discord.ui.Select):

    def __init__(self, target, officer):
        self.target = target
        self.officer = officer

        options = [
            discord.SelectOption(
                label=name,
                description=f"قيمة المخالفة: {amount:,}"
            )
            for name, amount in FINE_TYPES.items()
        ]

        super().__init__(
            placeholder="اختر المخالفة...",
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(self, interaction):

        if interaction.user.id != self.officer.id:
            return await interaction.response.send_message(
                "القائمة مخصصة للعسكري الذي بدأ إصدار المخالفة.",
                ephemeral=True
            )

        fine_name = self.values[0]
        amount = FINE_TYPES[fine_name]

        await interaction.response.edit_message(
            content=(
                f"تم اختيار **{fine_name}** بقيمة **{money(amount)}**.\n"
                "أرسل صورة المركبة خلال 120 ثانية."
            ),
            view=None
        )

        def check(message):
            return (
                message.author.id == self.officer.id
                and message.channel.id == interaction.channel_id
                and any(
                    attachment.content_type
                    and attachment.content_type.startswith("image/")
                    for attachment in message.attachments
                )
            )

        try:
            image_message = await bot.wait_for(
                "message",
                check=check,
                timeout=120
            )
        except asyncio.TimeoutError:
            return await interaction.followup.send(
                "انتهى الوقت. أعد الأمر `-مخالفة` للمحاولة."
            )

        image_url = next(
            attachment.url
            for attachment in image_message.attachments
            if attachment.content_type
            and attachment.content_type.startswith("image/")
        )

        with db() as con:
            cur = con.execute("""
                INSERT INTO fines(
                    user_id,officer_id,fine_name,amount,
                    image_url,created_at
                )
                VALUES(?,?,?,?,?,?)
            """, (
                self.target.id,
                self.officer.id,
                fine_name,
                amount,
                image_url,
                discord.utils.utcnow().isoformat()
            ))

            fine_id = cur.lastrowid

        embed = discord.Embed(
            title="🚨 تسجيل مخالفة مرورية",
            color=discord.Color.red()
        )

        embed.add_field(name="رقم المخالفة", value=f"#{fine_id}")
        embed.add_field(name="المخالف", value=self.target.mention)
        embed.add_field(name="العسكري", value=self.officer.mention)
        embed.add_field(name="المخالفة", value=fine_name, inline=False)
        embed.add_field(name="القيمة", value=money(amount))
        embed.set_image(url=image_url)

        await interaction.followup.send(embed=embed)

        try:
            await self.target.send(
                f"🚨 تم تسجيل مخالفة عليك.\n"
                f"رقم المخالفة: **#{fine_id}**\n"
                f"المخالفة: **{fine_name}**\n"
                f"القيمة: **{money(amount)}**\n"
                "تقدر تسددها من روم التسديد باستخدام `-تسديد`."
            )
        except discord.Forbidden:
            pass


class FineView(discord.ui.View):

    def __init__(self, target, officer):
        super().__init__(timeout=120)
        self.add_item(FineSelect(target, officer))


@bot.command(name="مخالفة")
async def create_fine(ctx, member: discord.Member = None):

    if not is_police(ctx.author):
        return await ctx.reply("هذا الأمر مخصص لرتبة الشرطة.")

    channel_id = get_setting("fines_channel")

    if channel_id is None:
        return await ctx.reply(
            "حدد روم المخالفات أولًا باستخدام "
            "`-تحديد_روم_المخالفات`."
        )

    if ctx.channel.id != channel_id:
        return await ctx.reply(f"استخدم الأمر في <#{channel_id}> فقط.")

    if member is None:
        return await ctx.reply("الاستخدام: `-مخالفة @العضو`")

    if member.bot or member.id == ctx.author.id:
        return await ctx.reply("ما تقدر تسجل مخالفة على هذا العضو.")

    await ctx.send(
        f"اختر نوع المخالفة للعضو {member.mention}:",
        view=FineView(member, ctx.author)
    )


@bot.command(name="مخالفاتي")
async def my_fines(ctx):

    with db() as con:
        rows = con.execute("""
            SELECT id,fine_name,amount,created_at,paid,waived
            FROM fines
            WHERE user_id=?
            ORDER BY id DESC LIMIT 20
        """, (ctx.author.id,)).fetchall()

    if not rows:
        return await ctx.reply("ما عندك مخالفات مسجلة.")

    lines = []

    for row in rows:
        if row["waived"]:
            status = "معفاة"
        elif row["paid"]:
            status = "مسددة"
        else:
            status = "غير مسددة"

        lines.append(
            f"`#{row['id']}` — {row['fine_name']} — "
            f"{money(row['amount'])} — **{status}**"
        )

    await ctx.reply("📋 **سجل مخالفاتك**\n" + "\n".join(lines))


class PayFineSelect(discord.ui.Select):

    def __init__(self, rows):
        options = [
            discord.SelectOption(
                label=f"#{row['id']} - {row['fine_name']}",
                description=f"المبلغ: {row['amount']:,}",
                value=str(row["id"])
            )
            for row in rows[:25]
        ]

        super().__init__(
            placeholder="اختر المخالفة التي تريد سدادها...",
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(self, interaction):

        fine_id = int(self.values[0])

        with db() as con:
            ensure_account(con, interaction.user.id)

            account = con.execute(
                "SELECT balance,frozen FROM accounts WHERE user_id=?",
                (interaction.user.id,)
            ).fetchone()

            if account["frozen"]:
                return await interaction.response.send_message(
                    "حسابك مجمّد ولا يمكنك السداد.",
                    ephemeral=True
                )

            fine = con.execute("""
                SELECT amount,fine_name,paid,waived
                FROM fines
                WHERE id=? AND user_id=?
            """, (fine_id, interaction.user.id)).fetchone()

            if not fine or fine["paid"] or fine["waived"]:
                return await interaction.response.send_message(
                    "هذه المخالفة غير متاحة أو تم سدادها.",
                    ephemeral=True
                )

            amount = fine["amount"]

            if account["balance"] < amount:
                return await interaction.response.send_message(
                    f"رصيدك لا يكفي. قيمة المخالفة **{money(amount)}**.",
                    ephemeral=True
                )

            cur = con.execute("""
                UPDATE fines SET paid=1
                WHERE id=? AND user_id=? AND paid=0 AND waived=0
            """, (fine_id, interaction.user.id))

            if cur.rowcount != 1:
                return await interaction.response.send_message(
                    "تمت معالجة هذه المخالفة مسبقًا.",
                    ephemeral=True
                )

            balance_update = con.execute("""
                UPDATE accounts
                SET balance=balance-?
                WHERE user_id=? AND balance>=?
            """, (amount, interaction.user.id, amount))

            if balance_update.rowcount != 1:
                raise RuntimeError("تعذر خصم قيمة المخالفة من الحساب.")

            log_finance(
                con, interaction.user.id, interaction.user.id,
                "سداد مخالفة", -amount, f"المخالفة #{fine_id}"
            )

        await interaction.response.edit_message(
            content=(
                f"✅ تم سداد مخالفة **{fine['fine_name']}** "
                f"بقيمة **{money(amount)}**."
            ),
            view=None
        )


class PayFineView(discord.ui.View):

    def __init__(self, rows):
        super().__init__(timeout=120)
        self.add_item(PayFineSelect(rows))


@bot.command(name="سداد", aliases=["تسديد"])
async def pay_fine(ctx):

    channel_id = get_setting("payment_channel")

    if channel_id is None:
        return await ctx.reply(
            "حدد روم التسديد باستخدام `-تحديد_روم_التسديد`."
        )

    if ctx.channel.id != channel_id:
        return await ctx.reply(f"استخدم الأمر في <#{channel_id}> فقط.")

    with db() as con:
        rows = con.execute("""
            SELECT id,fine_name,amount
            FROM fines
            WHERE user_id=? AND paid=0 AND waived=0
            ORDER BY id DESC LIMIT 25
        """, (ctx.author.id,)).fetchall()

    if not rows:
        return await ctx.reply("ما عليك أي مخالفات غير مسددة.")

    await ctx.send(
        "اختر المخالفة التي تريد سدادها:",
        view=PayFineView(rows)
    )


# ==================== الاعتراضات ====================

@bot.command(name="اعتراض")
async def appeal_fine(ctx, *, details=""):

    if "|" not in details:
        return await ctx.reply(
            "الاستخدام: `-اعتراض رقم_المخالفة | سبب الاعتراض`"
        )

    fine_text, reason = [
        part.strip() for part in details.split("|", 1)
    ]

    try:
        fine_id = int(fine_text.replace("#", ""))
    except ValueError:
        return await ctx.reply("رقم المخالفة غير صحيح.")

    if not reason:
        return await ctx.reply("اكتب سبب الاعتراض.")

    with db() as con:
        fine = con.execute("""
            SELECT id,paid,waived
            FROM fines
            WHERE id=? AND user_id=?
        """, (fine_id, ctx.author.id)).fetchone()

        if not fine:
            return await ctx.reply("المخالفة غير موجودة في سجلك.")

        if fine["paid"] or fine["waived"]:
            return await ctx.reply(
                "لا يمكن الاعتراض على مخالفة مسددة أو معفاة."
            )

        pending = con.execute("""
            SELECT id FROM appeals
            WHERE fine_id=? AND status='pending'
        """, (fine_id,)).fetchone()

        if pending:
            return await ctx.reply(
                "لديك اعتراض قيد المراجعة على هذه المخالفة."
            )

        con.execute("""
            INSERT INTO appeals(
                fine_id,user_id,reason,created_at
            )
            VALUES(?,?,?,?)
        """, (
            fine_id,
            ctx.author.id,
            reason,
            discord.utils.utcnow().isoformat()
        ))

        appeal_id = con.execute(
            "SELECT last_insert_rowid()"
        ).fetchone()[0]

    await ctx.reply(
        f"✅ تم إرسال اعتراضك رقم **#{appeal_id}** "
        f"على المخالفة **#{fine_id}**."
    )


@bot.command(name="الاعتراضات")
async def list_appeals(ctx):

    if not staff_check(ctx.author):
        return await ctx.reply("هذا الأمر للشرطة والإدارة فقط.")

    with db() as con:
        rows = con.execute("""
            SELECT id,fine_id,user_id,reason,created_at
            FROM appeals
            WHERE status='pending'
            ORDER BY id DESC LIMIT 20
        """).fetchall()

    if not rows:
        return await ctx.reply("لا توجد اعتراضات معلقة.")

    lines = []

    for row in rows:
        lines.append(
            f"**#{row['id']}** | مخالفة #{row['fine_id']} | "
            f"<@{row['user_id']}>\n"
            f"السبب: {row['reason']}"
        )

    await ctx.reply(
        "📋 **الاعتراضات المعلقة**\n\n" + "\n\n".join(lines)
    )


async def review_appeal(ctx, appeal_id, accepted, response):

    if not staff_check(ctx.author):
        return await ctx.reply("هذا الأمر للشرطة والإدارة فقط.")

    with db() as con:
        appeal = con.execute("""
            SELECT id,fine_id,user_id,status
            FROM appeals WHERE id=?
        """, (appeal_id,)).fetchone()

        if not appeal or appeal["status"] != "pending":
            return await ctx.reply(
                "الاعتراض غير موجود أو تمت مراجعته."
            )

        if accepted:
            fine = con.execute("""
                SELECT paid,waived FROM fines WHERE id=?
            """, (appeal["fine_id"],)).fetchone()

            if not fine or fine["paid"] or fine["waived"]:
                return await ctx.reply(
                    "المخالفة مسددة أو معفاة مسبقًا."
                )

            con.execute(
                "UPDATE fines SET waived=1 WHERE id=?",
                (appeal["fine_id"],)
            )

            status = "accepted"
            result_text = "تم قبول اعتراضك وإعفاؤك من المخالفة."

        else:
            status = "rejected"
            result_text = "تم رفض اعتراضك."

        con.execute("""
            UPDATE appeals
            SET status=?,reviewer_id=?,response=?,reviewed_at=?
            WHERE id=?
        """, (
            status,
            ctx.author.id,
            response or result_text,
            discord.utils.utcnow().isoformat(),
            appeal_id
        ))

    await ctx.reply(
        f"تمت مراجعة الاعتراض **#{appeal_id}**."
    )

    try:
        user = await bot.fetch_user(appeal["user_id"])
        await user.send(
            f"📋 نتيجة الاعتراض رقم **#{appeal_id}**:\n"
            f"{result_text}\n"
            f"رد المراجع: {response or 'لا يوجد'}"
        )
    except (discord.Forbidden, discord.NotFound):
        pass


@bot.command(name="قبول_اعتراض")
async def accept_appeal(ctx, appeal_id: int = None, *, response=""):

    if appeal_id is None:
        return await ctx.reply(
            "الاستخدام: `-قبول_اعتراض رقم_الاعتراض سبب_القبول`"
        )

    await review_appeal(ctx, appeal_id, True, response)


@bot.command(name="رفض_اعتراض")
async def reject_appeal(ctx, appeal_id: int = None, *, response=""):

    if appeal_id is None:
        return await ctx.reply(
            "الاستخدام: `-رفض_اعتراض رقم_الاعتراض سبب_الرفض`"
        )

    await review_appeal(ctx, appeal_id, False, response)


# ==================== إدارة المخالفات ====================

@bot.command(name="تفاصيل_مخالفة")
async def fine_details(ctx, fine_id: int = None):

    if fine_id is None:
        return await ctx.reply(
            "الاستخدام: `-تفاصيل_مخالفة رقم_المخالفة`"
        )

    with db() as con:
        row = con.execute(
            "SELECT * FROM fines WHERE id=?",
            (fine_id,)
        ).fetchone()

    if not row:
        return await ctx.reply("المخالفة غير موجودة.")

    if (
        ctx.author.id != row["user_id"]
        and not staff_check(ctx.author)
    ):
        return await ctx.reply(
            "ما عندك صلاحية عرض تفاصيل هذه المخالفة."
        )

    if row["waived"]:
        status = "معفاة"
    elif row["paid"]:
        status = "مسددة"
    else:
        status = "غير مسددة"

    embed = discord.Embed(
        title=f"تفاصيل المخالفة #{fine_id}",
        color=discord.Color.red()
    )

    embed.add_field(name="المخالف", value=f"<@{row['user_id']}>")
    embed.add_field(name="العسكري", value=f"<@{row['officer_id']}>")
    embed.add_field(
        name="نوع المخالفة",
        value=row["fine_name"],
        inline=False
    )
    embed.add_field(name="المبلغ", value=money(row["amount"]))
    embed.add_field(name="الحالة", value=status)
    embed.add_field(
        name="تاريخ التسجيل",
        value=row["created_at"],
        inline=False
    )

    embed.set_image(url=row["image_url"])
    await ctx.reply(embed=embed)


@bot.command(name="إعفاء")
async def waive_fine(ctx, member: discord.Member = None, fine_id: int = None):

    if not staff_check(ctx.author):
        return await ctx.reply("هذا الأمر للشرطة والإدارة فقط.")

    if member is None or fine_id is None:
        return await ctx.reply(
            "الاستخدام: `-إعفاء @العضو رقم_المخالفة`"
        )

    with db() as con:
        cur = con.execute("""
            UPDATE fines SET waived=1
            WHERE id=? AND user_id=? AND paid=0 AND waived=0
        """, (fine_id, member.id))

    if cur.rowcount == 0:
        return await ctx.reply(
            "المخالفة غير موجودة أو مسددة أو معفاة."
        )

    await ctx.reply(
        f"✅ تم إعفاء {member.mention} من المخالفة **#{fine_id}**."
    )


@bot.command(name="مضاعفة")
async def double_fine(ctx, member: discord.Member = None, fine_id: int = None):

    if not staff_check(ctx.author):
        return await ctx.reply("هذا الأمر للشرطة والإدارة فقط.")

    if member is None or fine_id is None:
        return await ctx.reply(
            "الاستخدام: `-مضاعفة @العضو رقم_المخالفة`"
        )

    with db() as con:
        row = con.execute("""
            SELECT amount FROM fines
            WHERE id=? AND user_id=? AND paid=0 AND waived=0
        """, (fine_id, member.id)).fetchone()

        if not row:
            return await ctx.reply(
                "المخالفة غير موجودة أو مسددة أو معفاة."
            )

        new_amount = row["amount"] * 2

        con.execute(
            "UPDATE fines SET amount=? WHERE id=?",
            (new_amount, fine_id)
        )

    await ctx.reply(
        f"تمت مضاعفة مخالفة {member.mention}.\n"
        f"المبلغ الجديد: **{money(new_amount)}**."
    )


@bot.command(name="حذف_مخالفة")
async def delete_fine(ctx, member: discord.Member = None, fine_id: int = None):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    if member is None or fine_id is None:
        return await ctx.reply(
            "الاستخدام: `-حذف_مخالفة @العضو رقم_المخالفة`"
        )

    with db() as con:
        row = con.execute("""
            SELECT paid,waived FROM fines
            WHERE id=? AND user_id=?
        """, (fine_id, member.id)).fetchone()

        if not row:
            return await ctx.reply("المخالفة غير موجودة.")

        if row["paid"] or row["waived"]:
            return await ctx.reply(
                "لا يمكن حذف مخالفة مسددة أو معفاة."
            )

        con.execute(
            "DELETE FROM appeals WHERE fine_id=?",
            (fine_id,)
        )

        con.execute(
            "DELETE FROM fines WHERE id=?",
            (fine_id,)
        )

    await ctx.reply(f"🗑️ تم حذف المخالفة **#{fine_id}**.")


# ==================== التنبيهات والمكافآت ====================

@bot.command(name="تنبيه")
async def warn_member(ctx, member: discord.Member = None, *, reason=""):

    if not staff_check(ctx.author):
        return await ctx.reply("هذا الأمر للشرطة والإدارة فقط.")

    if member is None or not reason:
        return await ctx.reply("الاستخدام: `-تنبيه @العضو السبب`")

    await ctx.reply(
        f"⚠️ تم إرسال تنبيه إلى {member.mention}.\n"
        f"السبب: {reason}"
    )

    try:
        await member.send(
            f"⚠️ لديك تنبيه من سيرفر **{ctx.guild.name}**.\n"
            f"السبب: {reason}"
        )
    except discord.Forbidden:
        pass


@bot.command(name="مكافأة")
async def reward_member(
    ctx,
    member: discord.Member = None,
    amount: int = None,
    *,
    reason=""
):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    if member is None or amount is None or amount <= 0:
        return await ctx.reply(
            "الاستخدام: `-مكافأة @العضو المبلغ السبب`"
        )

    with db() as con:
        ensure_account(con, member.id)

        con.execute(
            "UPDATE accounts SET balance=balance+? WHERE user_id=?",
            (amount, member.id)
        )

        log_finance(
            con, member.id, ctx.author.id,
            "مكافأة إدارية", amount, reason
        )

    await ctx.reply(
        f"🎁 تمت مكافأة {member.mention} بمبلغ **{money(amount)}**.\n"
        f"السبب: {reason or 'غير محدد'}"
    )


# ==================== تجميد الحسابات ====================

@bot.command(name="تجميد")
async def freeze_account(ctx, member: discord.Member = None):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    if member is None:
        return await ctx.reply("الاستخدام: `-تجميد @العضو`")

    with db() as con:
        ensure_account(con, member.id)

        con.execute(
            "UPDATE accounts SET frozen=1 WHERE user_id=?",
            (member.id,)
        )

    await ctx.reply(f"🔒 تم تجميد حساب {member.mention}.")


@bot.command(name="فك_تجميد")
async def unfreeze_account(ctx, member: discord.Member = None):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    if member is None:
        return await ctx.reply("الاستخدام: `-فك_تجميد @العضو`")

    with db() as con:
        ensure_account(con, member.id)

        con.execute(
            "UPDATE accounts SET frozen=0 WHERE user_id=?",
            (member.id,)
        )

    await ctx.reply(f"🔓 تم فك تجميد حساب {member.mention}.")


# ==================== السجل المالي ====================

@bot.command(name="سجل_مالي")
async def financial_history(ctx, member: discord.Member = None):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    target = member or ctx.author

    with db() as con:
        rows = con.execute("""
            SELECT action,amount,details,created_at
            FROM financial_logs
            WHERE user_id=?
            ORDER BY id DESC LIMIT 20
        """, (target.id,)).fetchall()

    if not rows:
        return await ctx.reply("لا توجد عمليات مالية مسجلة.")

    lines = []

    for row in rows:
        lines.append(
            f"**{row['action']}**: {money(row['amount'])}\n"
            f"التفاصيل: {row['details'] or 'لا يوجد'}\n"
            f"التاريخ: {row['created_at']}"
        )

    embed = discord.Embed(
        title=f"📒 السجل المالي - {target.display_name}",
        description="\n\n".join(lines),
        color=discord.Color.blue()
    )

    await ctx.reply(embed=embed)


# ==================== الإحصائيات ====================

@bot.command(name="إحصائيات")
async def statistics(ctx):

    if not is_admin(ctx.author):
        return await ctx.reply("هذا الأمر للإدارة فقط.")

    with db() as con:
        accounts = con.execute("""
            SELECT COUNT(*) AS total,COALESCE(SUM(balance),0) AS money
            FROM accounts
        """).fetchone()

        fines = con.execute("""
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN paid=1 THEN 1 ELSE 0 END) AS paid,
                SUM(CASE WHEN paid=0 AND waived=0 THEN 1 ELSE 0 END) AS unpaid,
                SUM(CASE WHEN waived=1 THEN 1 ELSE 0 END) AS waived
            FROM fines
        """).fetchone()

        products = con.execute(
            "SELECT COUNT(*) AS total FROM products"
        ).fetchone()["total"]

        appeals = con.execute("""
            SELECT COUNT(*) AS total
            FROM appeals WHERE status='pending'
        """).fetchone()["total"]

    embed = discord.Embed(
        title="📊 إحصائيات نظام SF",
        color=discord.Color.blurple()
    )

    embed.add_field(
        name="🏦 البنك",
        value=(
            f"عدد الحسابات: **{accounts['total']}**\n"
            f"إجمالي الأموال: **{money(accounts['money'])}**"
        ),
        inline=False
    )

    embed.add_field(
        name="🚨 المخالفات",
        value=(
            f"إجمالي المخالفات: **{fines['total'] or 0}**\n"
            f"المسددة: **{fines['paid'] or 0}**\n"
            f"غير المسددة: **{fines['unpaid'] or 0}**\n"
            f"المعفاة: **{fines['waived'] or 0}**"
        ),
        inline=False
    )

    embed.add_field(
        name="🛒 المتجر",
        value=f"عدد المنتجات: **{products}**",
        inline=True
    )

    embed.add_field(
        name="📋 الاعتراضات",
        value=f"المعلقة: **{appeals}**",
        inline=True
    )

    await ctx.reply(embed=embed)


# ==================== إعداد الرومات ====================

@bot.command(name="تحديد_روم_المخالفات")
@commands.has_permissions(manage_guild=True)
async def set_fines_channel(ctx):

    set_setting("fines_channel", ctx.channel.id)

    await ctx.reply(
        f"تم تحديد هذا الروم للمخالفات: {ctx.channel.mention}"
    )


@bot.command(name="تحديد_روم_التسديد")
@commands.has_permissions(manage_guild=True)
async def set_payment_channel(ctx):

    set_setting("payment_channel", ctx.channel.id)

    await ctx.reply(
        f"تم تحديد هذا الروم لتسديد المخالفات: {ctx.channel.mention}"
    )


@bot.command(name="الرومات")
@commands.has_permissions(manage_guild=True)
async def show_channels(ctx):

    fines_id = get_setting("fines_channel")
    payment_id = get_setting("payment_channel")

    await ctx.reply(
        f"🚔 روم المخالفات: "
        f"{f'<#{fines_id}>' if fines_id else 'غير محدد'}\n"
        f"💳 روم التسديد: "
        f"{f'<#{payment_id}>' if payment_id else 'غير محدد'}"
    )


# ==================== تشغيل ====================

if not TOKEN:
    raise RuntimeError(
        "ضع توكن البوت في متغير DISCORD_TOKEN قبل التشغيل."
    )

setup_db()
bot.run(TOKEN)
