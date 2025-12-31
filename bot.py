import discord
from discord.ext import commands, tasks
import logging
from logging.handlers import RotatingFileHandler
import os
import asyncio
import random
from dotenv import load_dotenv

from browser import AmazonBrowser
from utils import extract_price, add_new_items, delete_item_by_id, clear_all_items, extract_id, is_valid_amazon_url
from utils import init_db, save_price_to_db, get_all_items, update_item_price, delete_item_by_index, send_wechat, modify_target_price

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

# 数据库锁
db_lock = asyncio.Lock()

# 并发控制
MAX_CONCURRENT_TASKS = 3
sem = asyncio.Semaphore(MAX_CONCURRENT_TASKS)

@bot.event
async def on_ready():
    logging.info(f'Logging successfully! bot name: {bot.user}')
    # 机器人启动时检查数据库是否建好
    init_db()
    # 开启浏览器
    if not amazon_bot.browser:
        await amazon_bot.start()

    logging.info("System is waiting. Please enter !start in Discord for monitoring.")

@bot.event
async def on_disconnect():
#如果机器人没有连接情况
    logging.info("Bot disconnecting...")

async def check_one_item(item):
    item_id, name, url, target_price, last_price = item

    async with sem:
        try:
            # 随机延迟
            delay = random.uniform(1, 8)
            logging.info(f"Waiting {delay: .2f}s before checking {name}...")
            await asyncio.sleep(delay)

            logging.info(f"Checking: {name}")

            raw_text = await amazon_bot.fetch_price_text(url)

            if not raw_text:
                logging.warning(f"No text found for {name}")
                return
            
            current_price = extract_price(raw_text)

            if current_price:
                logging.info(f"{name}: Current €{current_price} | Target €{target_price}")

                # 1.更新数据库
                async with db_lock:
                    update_item_price(item_id, current_price)
                    save_price_to_db(name, current_price)

                # 2. 判断是否降价
                if current_price <= target_price:
                    if current_price != last_price:
                        logging.info(" Price dropped detected! Seending notifications...")

                        channel = bot.get_channel(CHANNEL_ID)
                        if channel:
                            msg = f" **Price Drop Warning** \n**{name}**\nCurrent: **€{current_price}** (Target: €{target_price})\n[Link]({url})"

                            # 计算差价
                            if last_price >0:
                                diff = round(current_price - last_price, 2)
                                if diff < 0:
                                    msg += f"\n Reduced by: €{abs(diff)}"
                                elif diff > 0:
                                    msg += f"\n Increased by: €{diff} (still in target)"

                            await channel.send(msg)

                            WeChat_text = (
                                f"📉 降价提醒: {name}\n"
                                f"当前: €{current_price} (目标: €{target_price})\n"
                                f"链接: {url}"
                            )

                            if last_price > 0:
                                diff = round(current_price - last_price, 2)
                                WeChat_text += f"\n(Difference than last check: €{diff})"

                            send_wechat(WeChat_text)
                            logging.info("Notification sent!")
                        else:
                            logging.error("Could not find Discord channel ID")
                    else:
                        logging.info(f"Price is good (€{current_price}), but no change from last check.")
                else:
                    logging.info(f"Price still high (Target: €{target_price})")
            else:
                logging.warning(f"Could not extract price number from: {raw_text}")
        
        except Exception as e:
            logging.error(f"Error checking {name}: {e}")
    
@tasks.loop(seconds = 200)
async def check_price_task():
    items = get_all_items()

    # 获取清单
    if not items:
        logging.warning("Database is empty! No items to check.")
        return
    
    logging.info(f"Starting concurrent check for {len(items)} items...")

    # 创建人物列表
    tasks = []
    for item in items:
        task = asyncio.create_task(check_one_item(item))
        tasks.append(task)
    
    # 并发执行任务
    await asyncio.gather(*tasks)
    logging.info("Batch check finished. Waiting for next cycle...")

@bot.command(name = "shutdown")
async def shutdown(ctx):
# 关闭bot
    await ctx.send("receive comamnd! clearing resources and offline")
    logging.info("receive !stop command, closing...")

    if check_price_task.is_running():
        check_price_task.cancel()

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

    async with db_lock:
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
    
    async with db_lock:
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
    async with db_lock:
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

    try:
        await amazon_bot.close()
    except:
        pass

    logging.info("Restarting browser engine...")
    await amazon_bot.start()

    check_price_task.start()
    await msg.delete()
    msg = "The system has been started\n" \
    "Robot is searching price\n" \
    "Bot will send message when the price is reduced\n" \
    "You can use (!stop) for stop monitoring\n" \
    "You can use (!add url target-price name) to add items\n" \
    "You can use (!delete [index]) to delete items\n" \
    "You can use (!list) to list the items in monitoring\n" \
    "You can use (!clear) to clear the list of all items\n" \
    "You can use (!shutdown) to make the bot offline \n" \
    "You can use (!watch) to see the price of the item you want directly\n" \
    "You can use (!edit-price) to edit the elder target price to new target price"
    await ctx.send(msg)
    send_wechat("test: Bot started!")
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
    # 不再暂停后台任务
    status_msg = await ctx.send(f"Request received for **{db_name}**. Waiting for browser slot...")

    try:
        async with sem:
            await status_msg.edit(content=f"Slot acquired! Fetching price for **{db_name}**...")
            raw_text = await amazon_bot.fetch_price_text(url)
            current_price = extract_price(raw_text)

            if current_price:
                async with db_lock:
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
                
                await status_msg.edit(content=None, embed = embed)
                logging.info(f"Manual check success: {db_name} is €{current_price}")        
            else:
                await status_msg.send(content=f"⚠️ Failed to extract price for **{db_name}**. Please check the link manually.")

    except Exception as e:
        logging.error(f"Manual check error: {e}")
        await ctx.send(f"❌ Error occurred: {e}")

@bot.command(name="edit-price")
async def edit_target_price(ctx, new_price: str, *, name: str):
    valid_price = extract_price(new_price)
    if valid_price is None:
        await ctx.send("Price format error.Please use real numbers")
        return
    
    items = get_all_items()
    target_item = None

    for item in items:
        db_name = item[1]
        if db_name.lower() == name.lower():
            target_item = item
            break

    if not target_item:
        await ctx.send(f"Couldn't find item named **{name}**.\nPlease use`!list` to check the exact name.")
        return
    
    real_id, db_name,url, old_target, current = target_item

    async with db_lock:
        success = modify_target_price(real_id, valid_price)

    if success:
        embed = discord.Embed(title="Target Price Updated", color=0x3498db)
        embed.add_field(name="Item", value=db_name, inline=False)
        embed.add_field(name="Old Target", value=f"€{old_target}", inline=True)
        embed.add_field(name="New Target", value=f"**€{valid_price}**", inline=True)
        embed.add_field(name="Link", value=f"[Product Link]({url})", inline=False)

        if current <= valid_price:
            embed.set_footer(text="Note: The current price is already below your new target!")
        else:
            embed.set_footer(text=f"Bot will alert you when price drops below €{valid_price}")
        await ctx.send(embed = embed)
        logging.info(f"User modified '{db_name}' target price to {valid_price}")

    else:
        await ctx.send(f"Failed to update price for **{db_name}**. Database error.")
        logging.error(f"Failed to modify target price for {db_name}")        

@edit_target_price.error
async def edit_error(ctx, error):
    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("Format wrong! Usage: `!edit <new_price> <name>`\nExample: `!edit 150 Sony Camera`")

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