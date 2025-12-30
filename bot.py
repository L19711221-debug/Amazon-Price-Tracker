import discord
from discord.ext import commands, tasks
import logging
from logging.handlers import RotatingFileHandler
import os
import asyncio
from dotenv import load_dotenv

from browser import AmazonBrowser
from utils import extract_price, add_new_items, delete_item_by_id, clear_all_items, extract_id, is_valid_amazon_url
from utils import init_db, save_price_to_db, get_all_items, update_item_price, delete_item_by_index

# 加载环境变量  自动读取.env文件
load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')
CHANNEL_ID = int(os.getenv('SONY_PRICE_CHANNEL_ID'))

# 配置日志
# 1. 创建logger
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# 2. 创建格式
formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')

# 3. 输出到控制台
console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)
logger.addHandler(console_handler)

# 4. 输出到文件
# maxBytes = 5MB: 文件保存到5MB就自动切割
# backupCount = 3: 只保留最近的3个日志文件
file_handler = RotatingFileHandler('bot.log', maxBytes=5*1024*1024, backupCount=3, encoding='utf-8')
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

# 设置bot
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix = '!', intents = intents)

amazon_bot = AmazonBrowser()


@bot.event
async def on_ready():
    logging.info(f'Logging successfully! bot name: {bot.user}')
    # 机器人启动时检查数据库是否建好
    init_db()
    # 开启浏览器
    await amazon_bot.start()
    # 开启循环任务
    logging.info("System is waiting. Please enter !start in Discord for monitoring.")

@bot.event
async def on_disconnect():
#如果机器人没有连接情况
    logging.info("Bot disconnecting...")
    await amazon_bot.close()

@tasks.loop(seconds=120)
# 查询网页
async def check_price_task():
    # 从数据库拿清单
    items = get_all_items()

    if not items:
        logging.warning("Database is empty! No items to check.")
        return
        # 结束函数 后面的代码都不运行
    
    logging.info(f"Start checking{len(items)} items...")

    # 开始遍历每一个商品
    # item的结构是元组: (id，name，url，target_price, current_price)
    for item in items:
        item_id, name, url, target_price, last_price = item
        try:
            logging.info(f"checking: {name}")

            raw_text = await amazon_bot.fetch_price_text(url)
            if raw_text:
                logging.info(f"catched initial text: {raw_text}")

                # 调用utils.py清洗数据
                current_price = extract_price(raw_text)

                if current_price:
                    logging.info(f"current price: {current_price} | target price: {target_price}")

                    # 更新数据库里面的"当前价格"
                    update_item_price(item_id, current_price)
                    # 存入历史记录
                    save_price_to_db(name, current_price)

                    if current_price <= target_price:
                        if current_price != last_price:                            
                            logging.info("price reduced! Trying to send message to bot")
                            channel = bot.get_channel(CHANNEL_ID)
                            if channel:
                                msg = f"price reduced warning \n {name} \n current price: {current_price} Target: {target_price} \n Link: {url}"

                                # 如果上次不是0 可以算一下差价
                                if last_price > 0:
                                    diff = round(current_price - last_price, 2)
                                    if diff < 0:
                                        msg += f"\n reduced than last check: {abs(diff)}"
                                    elif diff > 0:
                                        msg += f"\n increased than last check: {diff}(but still in the target range)"
                                
                                await channel.send(msg)
                            else:
                                logging.error("couldn't find channel")
                        else:
                            logging.info(f"The price is good (€{current_price}), but no change")
                    else:
                        logging.warning(f"Price is still high")
                else:
                    logging.warning(f"NO numbers found: {raw_text}")
            else:
                logging.warning("Haven't found price label. Please check debug.png")        
                
        # 接住错误  程序继续下一个循环  避免用户离线时程序出现错误直接退出
        except Exception as e:
            logging.error(f"Error when checking{url}: {e}")
        # 2秒延迟  模拟真人浏览
        await asyncio.sleep(8)

    logging.info("All this turn finished and in breaking...")

@bot.command(name = "shutdown")
async def shutdown(ctx):
# 关闭bot
    await ctx.send("receive comamnd! clearing resources and offline")
    logging.info("receive !stop command, closing...")

    if check_price_task.is_running():
        check_price_task.stop()

    await amazon_bot.close()

    await bot.close()

    logging.info("Bot has offline totally")
    
@bot.command(name = "add")
async def add(ctx, url:str, target_price: str, *, name: str):
# 通过!add指令加入新的监控商品
    if not is_valid_amazon_url(url):
        embed = discord.Embed(title= "Link is not valid", color=0xe74c3c)
        embed.description = "Only support amazon official link\n" \
        "Please not use other websites' links"
        await ctx.send(embed = embed)
        return
    
    Valid_price = extract_price(target_price)

    if Valid_price is None:
        embed = discord.Embed(title="The price's format is wrong", color=0xe74c3c)
        embed.description = f"Couldn't recognize price: '{target_price}'\n"\
        "Please use pure digits"
        await ctx.send(embed = embed)
        return
    
    msg = await ctx.send(f"Audit passed, adding: **{name}**...")

    success = add_new_items(name, url, Valid_price)

    await msg.delete()

    if success:
        embed = discord.Embed(title="Monitor added successfully", color = 0x00ff00)
        embed.add_field(name = "Item", value = name, inline = False)
        embed.add_field(name = "Target price", value = f"€{Valid_price}", inline = True)
        embed.add_field(name = "Link", value = f"[Click to ask]({url})", inline = True)
        await ctx.send(embed = embed)
        logging.info(f"User added new item: {name}")
    else:
        await ctx.send("added failed, please check log")

@add.error
async def add_error(ctx, error):
    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("Lose element! instruction: '!add <url> <target_price> <name>'")

@bot.command(name = "list")
async def list_items(ctx):
    # 列出所有正在监控商品
    items= get_all_items()

    if not items:
        await ctx.send("There's no any items in monitoring")
        return
    
    embed = discord.Embed(title = f"Monitor List ({len(items)})", color = 0x3498db)
    # 使用enumerate生成1，2，3的序号
    # index从1开始
    for index, item in enumerate(items, 1):

        real_id, name, url, target, current = item
        price_info = f"Current: **€{current}** (Target: €{target})"

        embed.add_field(
            name = f"{index}. {name}",
            value = f"{price_info} | [Link]({url})",
            inline = False
        )

    embed.set_footer(text = "Tips: use !delete <index> to delete items")
    await ctx.send(embed = embed)

@bot.command(name="delete")
async def delete_item(ctx, index: str):
    list_index = extract_id(index)

    if list_index is None:
        msg = f"Please input valid item_index"
        await ctx.send(msg)
        return
    
    delete_name = delete_item_by_index(list_index)

    if delete_name:
        embed = discord.Embed(
            title = "Deleted successfully",
            description = f"Deleted number {list_index} item: {delete_name}",
            color = 0x95a5a6,
        )
        await ctx.send(embed = embed)
        await list_items(ctx)
    
    else:
        msg = f"Couldn't found ID is '{list_index}' item. Please use !list to check first"
        await ctx.send(msg)

@bot.command(name = "clear")
async def clear_list(ctx):
    # 清空列表
    success = clear_all_items()
    if success:
        await ctx.send("The list has been cleared")
    else:
        await ctx.send("Clear failed, please check log first")

@bot.command(name = "start")
async def star_monitoring(ctx):
    if check_price_task.is_running():
        await ctx.send("Monitoring task is running")
        return
    msg = await ctx.send("Starting engine")

    check_price_task.start()

    await msg.delete()
    msg = "The system has been started\n" \
    "Robot is searching price\n" \
    "Bot will send message when the price is reduced\n" \
    "You can use (!stop) for stop monitoring\n" \
    "You can use (!add url target-ptice name) to add items\n" \
    "You can use (!delete [index]) to delete items\n" \
    "You can use (!list) to list the items in monitoring\n" \
    "You can use (!clear) to clear the list of all items\n" \
    "You can use (!shutdown) to make the bot offline "
    await ctx.send(msg)
    logging.info("User triggered !start command.")

@bot.command(name = "watch")
async def jump_to_item(ctx, *, name:str):
    items = get_all_items()
    target_item = None

    for item in items:
        db_name = item[1]
        if db_name.lower() == name.lower():
            target_item = item
            break

    if not target_item:
        await ctx.send(f"Couldn't found name **{name}** item \n Please use !list to check exactly name")
        return 
    
    real_id, db_name, url, target_price, last_price = target_item
    status_msg = await ctx.send(f"Pausing background task to check **{db_name}**...")
    was_running = check_price_task.is_running()
    if was_running:
        check_price_task.stop()
        logging.info("Background task paused for manual check")
        await asyncio.sleep(1)

    try:
        await status_msg.edit(content=f"Fetching price for **{db_name}**...")

        raw_text = await amazon_bot.fetch_price_text(url)
        current_price = extract_price(raw_text)

        if current_price:
            update_item_price(real_id,current_price)
            save_price_to_db(db_name, current_price)

            embed = discord.Embed(title="✅ Manual Check Completed", color=0xf1c40f)
            embed.add_field(name="Item", value=db_name, inline=False)
            embed.add_field(name="Target", value=f"€{target_price}", inline=True)
            embed.add_field(name="Current", value=f"**€{current_price}**", inline=True)
            embed.add_field(name="Link", value=f"[Click to visit]({url})", inline=False)

            if current_price <= target_price:
                embed.set_footer(text="Great! the price is within your target!")
            else:
                embed.set_footer(text = "Waiting for price drop...")
            await ctx.send(embed = embed)
            logging.info(f"Manual check success: {db_name} is €{current_price}")
        
        else:
            await ctx.send(f"⚠️ Failed to extract price for **{db_name}**. Please check the link manually.")

    except Exception as e:
        logging.error(f"Manual check error: {e}")
        await ctx.send(f"❌ Error occurred: {e}")

    finally:
        # 无论成功失败，必须把后台任务重新开起来！
        if was_running and not check_price_task.is_running():
            await status_msg.edit(content=f"✅ Check finished. Resuming background loop...")
            check_price_task.start()
            logging.info("▶️ Background task resumed.")
        else:
             # 如果本来就没开任务，就只删掉提示消息
             await status_msg.delete()

@bot.command(name="stop")
async def stop_monitoring(ctx):
    if check_price_task.is_running():
        check_price_task.stop()

        msg = "Monitoring has been stoped. \n If you need to recover, please enter !start"
        await ctx.send(msg)
        logging.info("Task paused by user.")
    else:
        await ctx.send("There're no task in running")
bot.run(TOKEN)