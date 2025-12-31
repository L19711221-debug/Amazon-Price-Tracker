import re
import os
import json
import logging
import sqlite3
import requests
import datetime

HISTORY_DB = 'amazon_data.db'
ITEMS_DB = 'items.db'

def init_db():
    # 初始化数据库： 如果表不存在  创建一个
    try:
        conn1 = sqlite3.connect(HISTORY_DB)
        cursor1 = conn1.cursor()
        # 创建列表： 包括id， 商品名， 价格， 时间
        cursor1.execute('''
            CREATE TABLE IF NOT EXISTS price_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_name TEXT,
                price REAL,
                record_time TEXT
            )
        ''')
        conn1.commit()
        conn1.close()
        logging.info("Database initialized successfully.")

        conn2 = sqlite3.connect(HISTORY_DB)
        cursor2 = conn2.cursor()
        # 创建列表： 包括id， 商品名， 价格， 时间
        cursor2.execute('''
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                url TEXT,
                target_price REAL,
                current_price REAL
            )
        ''')
        conn2.commit()
        conn2.close()
        logging.info("Database initialized successfully.")
    except Exception as e:
        logging.error(f"Failed to init DB: {e}") 

def save_price_to_db(product_name, price):
    try:
        conn = sqlite3.connect(HISTORY_DB)
        cursor = conn.cursor()

        current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        cursor.execute(
            "INSERT INTO price_history (product_name, price, record_time) VALUES(?, ?, ?)",
            (product_name, price, current_time)
        )

        conn.commit()
        conn.close()
        logging.info(f"Saved to DB: {price} at {current_time}")
    except Exception as e:
        logging.error(f"Failed to save price: {e}")

def is_valid_amazon_url(url):
    if not url:
        return False
    
    # ^https?://      -> 必须以http:// 或 https:// 开头
    # .*              -> 中间可以是任何字符(www, smile...)
    # (amazon | amzn) -> 必须包含amazon 或 amzn(短链)
    # \.              -> 必须有个点 (amazon.com, amazon.co.jp)
    pattern = r"^https?://.*(amazon|amzn)\..*"

    if re.match(pattern, url):
        return True
    else:
        logging.warning(f"Invalid URL detected: {url}")
        return False
def extract_price(raw_text):
    if not raw_text:
        return None
    try:
        clean_text = raw_text.replace(",", "")
        found_prices = re.findall(r"\d+\.?\d*", clean_text)

        if found_prices:
            price = float(found_prices[0])
            return price
        else:
            logging.warning(f"No numbers found in text: {raw_text}")
            return None
        
    except Exception as e:
        logging.error(f"Error cleaning price: {e}")
        return None

def extract_id(raw_text):
    if raw_text is None:
        return None
    try:
        clean_text = str(raw_text).replace("'", "").replace('"',"").strip()
        if clean_text.isdigit():
            return int(clean_text)
        return None
    except Exception:
        return None

def get_all_items():
    try:
        conn = sqlite3.connect(ITEMS_DB)
        cursor = conn.cursor()
        # 取出所有数据
        cursor.execute("SELECT id, name, url, target_price, current_price FROM items")
        items = cursor.fetchall()
        conn.close()
        return items
    except Exception as e:
        logging.error(f"Error loading items: {e}")
        return []
        # 返回多个结果时 []可以返回空列表  
        # 否则在bot.py里面for item in items:会直接报错

def get_item_by_index(index_starting_ar_1):
    # 根据列表显示的序号(1,2,3...)获取真实的商品数据
    items = get_all_items()
    
    if index_starting_ar_1 < 1 or index_starting_ar_1 > len(items):
        return None
    target_item = items[index_starting_ar_1 - 1]
    return target_item
    
def update_item_price(raw_id, new_price):
    item_id = extract_id(raw_id)
    if not item_id:
        return None
    try:
        conn = sqlite3.connect(ITEMS_DB)
        cursor = conn.cursor()
        cursor.execute("UPDATE items SET current_price = ? WHERE id = ?",
                       (new_price, item_id)
                    )
        conn.commit()
        conn.close()
    except Exception as e:
        logging.error(f"Error updating item price: {e}")

def add_new_items(name, url, target_price):
    try:
        conn = sqlite3.connect(ITEMS_DB)
        cursor = conn.cursor()

        cursor.execute(
            "INSERT INTO items (name, url, target_price, current_price) VALUES (?, ?, ?, ?)",
            (name, url, target_price, 0.0)
        )
    
        conn.commit()
        conn.close()
        logging.info(f"Database:Added new item '{name}'")
        return True
    except Exception as e:
        logging.error(f"Database Error adding item: {e}")
        return False

def delete_item_by_id(raw_id):
    # 根据商品id删除商品
    item_id = extract_id(raw_id)
    if not item_id:
        return None
    try:
        conn = sqlite3.connect(ITEMS_DB)
        cursor = conn.cursor()
        # 检查ID是否存在
        cursor.execute("SELECT name FROM items WHERE id = ?", (item_id,))
        item = cursor.fetchone()

        if item:
            cursor.execute("DELETE FROM items WHERE id = ?", (item_id,))
            conn.commit()
            conn.close()
            # 返回被删除商品名字
            return item[0]
        else:
            conn.close()
            return None
    except Exception as e:
        logging.error(f"Error deleting item: {e}")
        return None
        # 要返回具体单个结果但是什么都没拿到

def delete_item_by_index(index):
    # 根据列表序号删除商品
    target_item = get_item_by_index(index)
    if target_item:
        real_id = target_item[0]
        name = target_item[1]

        # 通过真实ID删除
        delete_item_by_id(real_id)
        return name
    else:
        return None
    
def clear_all_items():
    # 清空所有监控
    try:
        conn = sqlite3.connect(ITEMS_DB)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM items")
        conn.commit()
        conn.close()
        return True
    
    except Exception as e:
        logging.error(f"Error clearing items: {e}")
        return False

def send_wechat(ctx):
    WE_TOKEN = os.getenv('PUSHPLUS_TOKEN')

    if not WE_TOKEN:
        logging.error("False: haven't setted up Wechat environment variable")
        return False
    
    url = 'http://www.pushplus.plus/send'
    title = ctx.split('\n')[0] if '\n' in ctx else "PRICE TRACKER monitoring notification"

    data = {
        "token": WE_TOKEN,
        "tytle": title,
        "content": ctx,
        "template": "html",
    }

    data["content"] = ctx.replace("\n", "<br>")

    try:
        r = requests.post(url, json=data)
        res = r.json()
        if res['errcode'] == 200:
            return True
        else:
            logging.error(f"Wechat sent faild: {res}")
            return False
    except Exception as e:
        print(f"Message sent request failed: {e}")
        return False
    
def modify_target_price(real_id, new_target_price):
    # 直接修改数据库中指定商品的预期价格
    try:
        conn = sqlite3.connect("items.db")
        cursor = conn.cursor()

        cursor.execute("UPDATE items SET target_price = ? WHERE id = ?", (new_target_price, real_id))

        conn.commit()
        conn.close()
        return True
    except Exception as e:
        logging.error(f"Update target price error: {e}")
        return False