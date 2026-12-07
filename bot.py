import os
import sqlite3
from datetime import date, timedelta

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')
DAILY_AMOUNT = int(os.getenv('DAILY_AMOUNT', '500'))
SALARY_AMOUNT = int(os.getenv('SALARY_AMOUNT', '1500'))
CURRENCY = os.getenv('CURRENCY', 'ريال')
POLICE_ROLE_ID = 1575295440851570748
DB = 'bank.sqlite3'

FINE_TYPES = {
    'السرعة الزائدة': 1500,
    'قطع الإشارة': 2000,
    'القيادة المتهورة': 2500,
    'عدم الالتزام بالمسار': 750,
    'الوقوف الخاطئ': 500,
    'التفحيط': 5000,
    'إزعاج / استخدام المنبه': 500,
    'مخالفة أنظمة المرور': 1000,
}


def db():
    return sqlite3.connect(DB)


def setup_db():
    with db() as con:
        con.execute('''CREATE TABLE IF NOT EXISTS accounts (
            user_id INTEGER PRIMARY KEY,
            balance INTEGER NOT NULL DEFAULT 0,
            last_daily TEXT,
            last_salary TEXT
        )''')
        con.execute('''CREATE TABLE IF NOT EXISTS bot_settings (
            key TEXT PRIMARY KEY, value INTEGER NOT NULL
        )''')
        con.execute('''CREATE TABLE IF NOT EXISTS fines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            officer_id INTEGER NOT NULL,
            fine_name TEXT NOT NULL,
            amount INTEGER NOT NULL,
            image_url TEXT NOT NULL,
            created_at TEXT NOT NULL,
            paid INTEGER NOT NULL DEFAULT 0
        )''')
        con.execute('''CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL COLLATE NOCASE UNIQUE,
            price INTEGER NOT NULL CHECK(price > 0),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )''')


def get_balance(user_id):
    with db() as con:
        con.execute('INSERT OR IGNORE INTO accounts(user_id) VALUES(?)', (user_id,))
        return con.execute(
            'SELECT balance FROM accounts WHERE user_id=?',
            (user_id,)
        ).fetchone()[0]


def change_balance(user_id, amount):
    with db() as con:
        con.execute('INSERT OR IGNORE INTO accounts(user_id) VALUES(?)', (user_id,))
        con.execute(
            'UPDATE accounts SET balance=balance+? WHERE user_id=?',
            (amount, user_id)
        )


def is_admin(member):
    return member.guild_permissions.manage_guild


def is_police(member):
    return any(role.id == POLICE_ROLE_ID for role in member.roles)


def get_setting(key):
    with db() as con:
        row = con.execute(
            'SELECT value FROM bot_settings WHERE key=?',
            (key,)
        ).fetchone()
        return row[0] if row else None


def set_setting(key, value):
    with db() as con:
        con.execute('''INSERT INTO bot_settings(key,value) VALUES(?,?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value''', (key, value))


intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(
    command_prefix='-',
    intents=intents,
    help_command=None
)


@bot.event
async def on_ready():
    setup_db()
    print(f'تم تشغيل البوت: {bot.user}')


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        return await ctx.reply('ما عندك صلاحية استخدام الأمر.')

    if isinstance(error, commands.BadArgument):
        return await ctx.reply('تأكد من المنشن أو البيانات المكتوبة.')

    if isinstance(error, commands.CommandNotFound):
        return

    if isinstance(error, commands.MissingRequiredArgument):
        return await ctx.reply('ناقص بيانات للأمر. تأكد من طريقة الاستخدام.')

    raise error


# ---------------- البنك ----------------

@bot.command(name='رصيدي')
async def prefix_balance(ctx):
    amount = get_balance(ctx.author.id)

    embed = discord.Embed(
        title='💳 المحفظة البنكية',
        color=discord.Color.green()
    )

    embed.set_author(
        name=ctx.author.display_name,
        icon_url=ctx.author.display_avatar.url
    )

    embed.add_field(
        name='الرصيد الحالي',
        value=f'**{amount:,} {CURRENCY}**',
        inline=False
    )

    embed.set_footer(text='نظام البنك • SF')

    await ctx.reply(embed=embed)


@bot.command(name='تحويل')
async def prefix_transfer(ctx, member: discord.Member = None, amount: int = None):
    if member is None or amount is None or amount <= 0:
        return await ctx.reply('الاستخدام: `-تحويل @العضو المبلغ`')

    if member.bot or member.id == ctx.author.id:
        return await ctx.reply('ما تقدر تحول لهذا العضو.')

    with db() as con:
        con.execute(
            'INSERT OR IGNORE INTO accounts(user_id) VALUES(?)',
            (ctx.author.id,)
        )

        con.execute(
            'INSERT OR IGNORE INTO accounts(user_id) VALUES(?)',
            (member.id,)
        )

        bal = con.execute(
            'SELECT balance FROM accounts WHERE user_id=?',
            (ctx.author.id,)
        ).fetchone()[0]

        if bal < amount:
            return await ctx.reply('رصيدك ما يكفي.')

        con.execute(
            'UPDATE accounts SET balance=balance-? WHERE user_id=?',
            (amount, ctx.author.id)
        )

        con.execute(
            'UPDATE accounts SET balance=balance+? WHERE user_id=?',
            (amount, member.id)
        )

    await ctx.reply(
        f'✅ تم تحويل **{amount:,} {CURRENCY}** إلى {member.mention}.'
    )


@bot.command(name='ايداع', aliases=['إيداع'])
async def prefix_deposit(ctx, amount: int = None):
    await ctx.reply(
        'الرصيد البنكي هو رصيدك داخل البوت؛ '
        'ما فيه رصيد نقدي منفصل للإيداع حالياً.'
    )


@bot.command(name='سحب')
async def prefix_withdraw(ctx, amount: int = None):
    if amount is None or amount <= 0:
        return await ctx.reply('الاستخدام: `-سحب المبلغ`')

    with db() as con:
        con.execute(
            'INSERT OR IGNORE INTO accounts(user_id) VALUES(?)',
            (ctx.author.id,)
        )

        bal = con.execute(
            'SELECT balance FROM accounts WHERE user_id=?',
            (ctx.author.id,)
        ).fetchone()[0]

        if bal < amount:
            return await ctx.reply('رصيدك ما يكفي.')

        con.execute(
            'UPDATE accounts SET balance=balance-? WHERE user_id=?',
            (amount, ctx.author.id)
        )

    await ctx.reply(f'تم سحب **{amount:,} {CURRENCY}**.')


@bot.command(name='يومي')
async def prefix_daily(ctx):
    today = date.today().isoformat()

    with db() as con:
        con.execute(
            'INSERT OR IGNORE INTO accounts(user_id) VALUES(?)',
            (ctx.author.id,)
        )

        row = con.execute(
            'SELECT last_daily FROM accounts WHERE user_id=?',
            (ctx.author.id,)
        ).fetchone()

        if row[0] == today:
            return await ctx.reply('استلمت مكافأتك اليومية بالفعل.')

        con.execute(
            'UPDATE accounts SET balance=balance+?, last_daily=? WHERE user_id=?',
            (DAILY_AMOUNT, today, ctx.author.id)
        )

    await ctx.reply(
        f'🎁 استلمت مكافأتك اليومية: **{DAILY_AMOUNT:,} {CURRENCY}**.'
    )


@bot.command(name='راتب')
async def prefix_salary(ctx):
    today = date.today()

    with db() as con:
        con.execute(
            'INSERT OR IGNORE INTO accounts(user_id) VALUES(?)',
            (ctx.author.id,)
        )

        last = con.execute(
            'SELECT last_salary FROM accounts WHERE user_id=?',
            (ctx.author.id,)
        ).fetchone()[0]

        if last and today - date.fromisoformat(last) < timedelta(days=7):
            return await ctx.reply('تقدر تستلم راتبك مرة كل 7 أيام.')

        con.execute(
            'UPDATE accounts SET balance=balance+?, last_salary=? WHERE user_id=?',
            (SALARY_AMOUNT, today.isoformat(), ctx.author.id)
        )

    await ctx.reply(
        f'💼 استلمت راتبك: **{SALARY_AMOUNT:,} {CURRENCY}**.'
    )


@bot.command(name='اضافة')
async def prefix_add(ctx, member: discord.Member = None, amount: int = None):
    if not is_admin(ctx.author):
        return await ctx.reply('هذا الأمر للإدارة فقط.')

    if member is None or amount is None or amount <= 0:
        return await ctx.reply('الاستخدام: `-اضافة @العضو المبلغ`')

    change_balance(member.id, amount)

    await ctx.reply(
        f'تمت إضافة **{amount:,} {CURRENCY}** إلى {member.mention}.'
    )


@bot.command(name='خصم')
async def prefix_remove(ctx, member: discord.Member = None, amount: int = None):
    if not is_admin(ctx.author):
        return await ctx.reply('هذا الأمر للإدارة فقط.')

    if member is None or amount is None or amount <= 0:
        return await ctx.reply('الاستخدام: `-خصم @العضو المبلغ`')

    with db() as con:
        con.execute(
            'INSERT OR IGNORE INTO accounts(user_id) VALUES(?)',
            (member.id,)
        )

        bal = con.execute(
            'SELECT balance FROM accounts WHERE user_id=?',
            (member.id,)
        ).fetchone()[0]

        if bal < amount:
            return await ctx.reply('رصيد العضو أقل من المبلغ.')

        con.execute(
            'UPDATE accounts SET balance=balance-? WHERE user_id=?',
            (amount, member.id)
        )

    await ctx.reply(
        f'تم خصم **{amount:,} {CURRENCY}** من {member.mention}.'
    )


@bot.command(name='تصفير')
async def prefix_reset(ctx, member: discord.Member = None):
    if not is_admin(ctx.author):
        return await ctx.reply('هذا الأمر للإدارة فقط.')

    if member is None:
        return await ctx.reply('الاستخدام: `-تصفير @العضو`')

    with db() as con:
        con.execute(
            'INSERT OR IGNORE INTO accounts(user_id) VALUES(?)',
            (member.id,)
        )

        con.execute(
            'UPDATE accounts SET balance=0 WHERE user_id=?',
            (member.id,)
        )

    await ctx.reply(f'تم تصفير رصيد {member.mention}.')


@bot.command(name='كشف')
async def prefix_statement(ctx, member: discord.Member = None):
    if not is_admin(ctx.author):
        return await ctx.reply('هذا الأمر للإدارة فقط.')

    if member is None:
        return await ctx.reply('الاستخدام: `-كشف @العضو`')

    await ctx.reply(
        f'رصيد {member.mention}: **{get_balance(member.id):,} {CURRENCY}**.'
    )


@bot.command(name='صرف_رواتب')
async def prefix_pay_role(ctx, role: discord.Role = None, amount: int = None):
    if not is_admin(ctx.author):
        return await ctx.reply('هذا الأمر للإدارة فقط.')

    if role is None or amount is None or amount <= 0:
        return await ctx.reply('الاستخدام: `-صرف_رواتب @الرتبة المبلغ`')

    if role.is_default():
        return await ctx.reply('ما تقدر تصرف رواتب لرتبة الجميع.')

    members = [
        m for m in ctx.guild.members
        if role in m.roles and not m.bot
    ]

    if not members:
        return await ctx.reply('ما فيه أعضاء يحملون هذي الرتبة.')

    with db() as con:
        for member in members:
            con.execute(
                'INSERT OR IGNORE INTO accounts(user_id) VALUES(?)',
                (member.id,)
            )

            con.execute(
                'UPDATE accounts SET balance=balance+? WHERE user_id=?',
                (amount, member.id)
            )

    await ctx.reply(
        f'💰 تم صرف **{amount:,} {CURRENCY}** لـ **{len(members)}** عضو.'
    )


# ---------------- المتجر ----------------

@bot.command(name='اضافة_منتج')
async def add_product(ctx, *, details: str = ''):
    if not is_admin(ctx.author):
        return await ctx.reply('هذا الأمر للإدارة فقط.')

    if '|' not in details:
        return await ctx.reply(
            'الاستخدام: `-اضافة_منتج اسم المنتج | السعر`'
        )

    name, price_text = [
        part.strip() for part in details.rsplit('|', 1)
    ]

    try:
        price = int(price_text)
    except ValueError:
        return await ctx.reply('السعر لازم يكون رقم صحيح.')

    if not name or len(name) > 90 or price <= 0:
        return await ctx.reply(
            'تأكد من اسم المنتج والسعر (أكبر من صفر).'
        )

    try:
        with db() as con:
            con.execute(
                'INSERT INTO products(name, price) VALUES(?,?)',
                (name, price)
            )
    except sqlite3.IntegrityError:
        return await ctx.reply(
            'هذا المنتج موجود مسبقاً. استخدم اسم مختلف.'
        )

    await ctx.reply(
        f'✅ تمت إضافة **{name}** إلى المتجر '
        f'بسعر **{price:,} {CURRENCY}**.'
    )


@bot.command(name='حذف_منتج')
async def delete_product(ctx, *, name: str = ''):
    if not is_admin(ctx.author):
        return await ctx.reply('هذا الأمر للإدارة فقط.')

    if not name.strip():
        return await ctx.reply(
            'الاستخدام: `-حذف_منتج اسم المنتج`'
        )

    with db() as con:
        cur = con.execute(
            'DELETE FROM products WHERE name=? COLLATE NOCASE',
            (name.strip(),)
        )

    if cur.rowcount == 0:
        return await ctx.reply('ما لقيت منتج بهذا الاسم.')

    await ctx.reply(
        f'🗑️ تم حذف المنتج **{name.strip()}**.'
    )


@bot.command(name='متجر')
async def prefix_shop(ctx):
    with db() as con:
        rows = con.execute(
            'SELECT id, name, price FROM products ORDER BY id'
        ).fetchall()

    if not rows:
        return await ctx.reply(
            '🛒 **المتجر**\nلا توجد منتجات مضافة حالياً.'
        )

    embed = discord.Embed(
        title='🛒 متجر SF',
        description='استخدم `-شراء اسم المنتج` للشراء.',
        color=discord.Color.gold()
    )

    for product_id, name, price in rows[:25]:
        embed.add_field(
            name=f'#{product_id} • {name}',
            value=f'السعر: **{price:,} {CURRENCY}**',
            inline=False
        )

    await ctx.reply(embed=embed)


@bot.command(name='شراء')
async def buy_product(ctx, *, name: str = ''):
    if not name.strip():
        return await ctx.reply(
            'الاستخدام: `-شراء اسم المنتج`'
        )

    with db() as con:
        product = con.execute(
            'SELECT id, name, price FROM products WHERE name=? COLLATE NOCASE',
            (name.strip(),)
        ).fetchone()

        if not product:
            return await ctx.reply(
                'المنتج غير موجود. استخدم `-متجر` لعرض المنتجات.'
            )

        product_id, product_name, price = product

        con.execute(
            'INSERT OR IGNORE INTO accounts(user_id) VALUES(?)',
            (ctx.author.id,)
        )

        balance = con.execute(
            'SELECT balance FROM accounts WHERE user_id=?',
            (ctx.author.id,)
        ).fetchone()[0]

        if balance < price:
            return await ctx.reply(
                f'رصيدك ما يكفي. سعر المنتج **{price:,} {CURRENCY}** '
                f'ورصيدك **{balance:,} {CURRENCY}**.'
            )

        con.execute(
            'UPDATE accounts SET balance=balance-? WHERE user_id=?',
            (price, ctx.author.id)
        )

    await ctx.reply(
        f'🎉 تم شراء **{product_name}** بنجاح!\n'
        f'💵 السعر: **{price:,} {CURRENCY}**\n'
        f'💳 رصيدك المتبقي: **{balance-price:,} {CURRENCY}**'
    )


# ---------------- نظام المخالفات ----------------

class FineSelect(discord.ui.Select):
    def __init__(self, target, officer):
        self.target = target
        self.officer = officer

        options = [
            discord.SelectOption(
                label=n,
                description=f'قيمة المخالفة: {a:,}'
            )
            for n, a in FINE_TYPES.items()
        ]

        super().__init__(
            placeholder='اختر المخالفة...',
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.officer.id:
            return await interaction.response.send_message(
                'القائمة مخصصة للعسكري الذي بدأ إصدار المخالفة.',
                ephemeral=True
            )

        fine_name = self.values[0]
        amount = FINE_TYPES[fine_name]

        await interaction.response.edit_message(
            content=(
                f'تم اختيار **{fine_name}** بقيمة **{amount:,}**.\n'
                f'أرسل صورة المركبة هنا خلال 120 ثانية.'
            ),
            view=None
        )

        def check(message):
            return (
                message.author.id == self.officer.id
                and message.channel.id == interaction.channel_id
                and any(
                    a.content_type and a.content_type.startswith('image/')
                    for a in message.attachments
                )
            )

        try:
            image_message = await bot.wait_for(
                'message',
                check=check,
                timeout=120
            )
        except TimeoutError:
            return await interaction.followup.send(
                'انتهى الوقت. أعد الأمر `-مخالفة` للمحاولة من جديد.'
            )

        image_url = image_message.attachments[0].url

        with db() as con:
            con.execute(
                '''INSERT INTO fines(
                    user_id,officer_id,fine_name,amount,image_url,created_at
                ) VALUES(?,?,?,?,?,?)''',
                (
                    self.target.id,
                    self.officer.id,
                    fine_name,
                    amount,
                    image_url,
                    discord.utils.utcnow().isoformat()
                )
            )

        embed = discord.Embed(
            title='🚨 تسجيل مخالفة مرورية',
            color=discord.Color.red()
        )

        embed.add_field(
            name='المخالف',
            value=self.target.mention,
            inline=True
        )

        embed.add_field(
            name='العسكري',
            value=self.officer.mention,
            inline=True
        )

        embed.add_field(
            name='المخالفة',
            value=fine_name,
            inline=False
        )

        embed.add_field(
            name='القيمة',
            value=f'{amount:,} {CURRENCY}',
            inline=True
        )

        embed.set_image(url=image_url)

        await interaction.followup.send(embed=embed)

        try:
            await self.target.send(
                f'🚨 تم تسجيل مخالفة عليك.\n'
                f'المخالفة: **{fine_name}**\n'
                f'القيمة: **{amount:,} {CURRENCY}**\n'
                f'تقدر تسددها من روم التسديد باستخدام `-تسديد`.'
            )
        except discord.Forbidden:
            pass


class FineView(discord.ui.View):
    def __init__(self, target, officer):
        super().__init__(timeout=120)
        self.add_item(FineSelect(target, officer))


@bot.command(name='مخالفة')
async def create_fine(ctx, member: discord.Member = None):
    if not isinstance(ctx.author, discord.Member) or not is_police(ctx.author):
        return await ctx.reply(
            'هذا الأمر مخصص لرتبة الشرطة.'
        )

    channel_id = get_setting('fines_channel')

    if channel_id is None:
        return await ctx.reply(
            'حدد روم المخالفات أولاً باستخدام '
            '`-تحديد_روم_المخالفات` داخل الروم المطلوب.'
        )

    if ctx.channel.id != channel_id:
        return await ctx.reply(
            f'استخدم الأمر في <#{channel_id}> فقط.'
        )

    if member is None:
        return await ctx.reply(
            'الاستخدام: `-مخالفة @العضو`'
        )

    if member.bot or member.id == ctx.author.id:
        return await ctx.reply(
            'ما تقدر تسجل مخالفة على هذا العضو.'
        )

    await ctx.send(
        f'اختر نوع المخالفة للعضو {member.mention}:',
        view=FineView(member, ctx.author)
    )


@bot.command(name='مخالفاتي')
async def my_fines(ctx):
    with db() as con:
        rows = con.execute(
            '''SELECT id,fine_name,amount,created_at,paid
            FROM fines
            WHERE user_id=?
            ORDER BY id DESC LIMIT 15''',
            (ctx.author.id,)
        ).fetchall()

    if not rows:
        return await ctx.reply(
            'ما عندك مخالفات مسجلة.'
        )

    lines = [
        f"`#{r[0]}` — {r[1]} — {r[2]:,} {CURRENCY} — "
        f"{'مسددة' if r[4] else 'غير مسددة'}"
        for r in rows
    ]

    await ctx.reply(
        '📋 **سجل مخالفاتك**\n' + '\n'.join(lines)
    )


class PayFineSelect(discord.ui.Select):
    def __init__(self, rows):
        options = [
            discord.SelectOption(
                label=f'#{r[0]} - {r[1]}',
                description=f'المبلغ: {r[2]:,}',
                value=str(r[0])
            )
            for r in rows[:25]
        ]

        super().__init__(
            placeholder='اختر المخالفة التي تريد سدادها...',
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        fine_id = int(self.values[0])

        with db() as con:
            row = con.execute(
                'SELECT amount,fine_name,paid FROM fines WHERE id=? AND user_id=?',
                (fine_id, interaction.user.id)
            ).fetchone()

            if not row or row[2]:
                return await interaction.response.send_message(
                    'هذه المخالفة غير متاحة أو تم سدادها.',
                    ephemeral=True
                )

            amount, name, _ = row

            con.execute(
                'INSERT OR IGNORE INTO accounts(user_id) VALUES(?)',
                (interaction.user.id,)
            )

            balance = con.execute(
                'SELECT balance FROM accounts WHERE user_id=?',
                (interaction.user.id,)
            ).fetchone()[0]

            if balance < amount:
                return await interaction.response.send_message(
                    f'رصيدك لا يكفي. قيمة المخالفة '
                    f'**{amount:,} {CURRENCY}**.',
                    ephemeral=True
                )

            con.execute(
                'UPDATE accounts SET balance=balance-? WHERE user_id=?',
                (amount, interaction.user.id)
            )

            con.execute(
                'UPDATE fines SET paid=1 WHERE id=? AND user_id=? AND paid=0',
                (fine_id, interaction.user.id)
            )

        await interaction.response.edit_message(
            content=(
                f'✅ تم سداد مخالفة **{name}** '
                f'بقيمة **{amount:,} {CURRENCY}**.'
            ),
            view=None
        )


class PayFineView(discord.ui.View):
    def __init__(self, rows):
        super().__init__(timeout=120)
        self.add_item(PayFineSelect(rows))


@bot.command(name='سداد', aliases=['تسديد'])
async def pay_fine(ctx):
    channel_id = get_setting('payment_channel')

    if channel_id is None:
        return await ctx.reply(
            'حدد روم التسديد أولاً باستخدام '
            '`-تحديد_روم_التسديد` داخل الروم المطلوب.'
        )

    if ctx.channel.id != channel_id:
        return await ctx.reply(
            f'استخدم الأمر في <#{channel_id}> فقط.'
        )

    with db() as con:
        rows = con.execute(
            '''SELECT id,fine_name,amount FROM fines
            WHERE user_id=? AND paid=0
            ORDER BY id DESC LIMIT 25''',
            (ctx.author.id,)
        ).fetchall()

    if not rows:
        return await ctx.reply(
            'ما عليك أي مخالفات غير مسددة.'
        )

    await ctx.send(
        'اختر المخالفة التي تريد سدادها:',
        view=PayFineView(rows)
    )


# ---------------- إعداد الرومات ----------------

@bot.command(name='تحديد_روم_المخالفات')
@commands.has_permissions(manage_guild=True)
async def set_fines_channel(ctx):
    set_setting('fines_channel', ctx.channel.id)

    await ctx.reply(
        f'تم تحديد هذا الروم للمخالفات: {ctx.channel.mention}'
    )


@bot.command(name='تحديد_روم_التسديد')
@commands.has_permissions(manage_guild=True)
async def set_payment_channel(ctx):
    set_setting('payment_channel', ctx.channel.id)

    await ctx.reply(
        f'تم تحديد هذا الروم لتسديد المخالفات: {ctx.channel.mention}'
    )


@bot.command(name='الرومات')
@commands.has_permissions(manage_guild=True)
async def show_channels(ctx):
    fines_id = get_setting('fines_channel')
    payment_id = get_setting('payment_channel')

    await ctx.reply(
        f"🚔 روم المخالفات: "
        f"{f'<#{fines_id}>' if fines_id else 'غير محدد'}\n"
        f"💳 روم التسديد: "
        f"{f'<#{payment_id}>' if payment_id else 'غير محدد'}"
    )


if not TOKEN:
    raise RuntimeError(
        'ضع توكن البوت في متغير DISCORD_TOKEN قبل التشغيل.'
    )

setup_db()
bot.run(TOKEN)
