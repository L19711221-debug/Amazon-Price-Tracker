# 🛒 Amazon Price Tracker Bot for Discord

<div align="center">

![Python](https://img.shields.io/badge/Python-3.9%2B-blue?style=for-the-badge&logo=python)
![Discord.py](https://img.shields.io/badge/Discord.py-2.0%2B-5865F2?style=for-the-badge&logo=discord)
![Playwright](https://img.shields.io/badge/Playwright-Browser-45ba4b?style=for-the-badge&logo=google-chrome)
![SQLite](https://img.shields.io/badge/SQLite-Database-003B57?style=for-the-badge&logo=sqlite)

**An intelligent, discreet and efficient Amazon price monitoring bot**
<br>
Add products via Discord commands, automatically track price changes, and receive instant notifications when prices drop.

[Functions](#-Functions) • [Install Guide](#-Install_Guide) • [Instructions](#-Insructions) • [Effect Demonstration](#-Effect_Demonstration)

</div>

---

## 📖 Intruction

This project is a Bot base on Python's Discord, use **Playwright** imitate human browser to catch Amazon's items' price, Effectively circumvent anti-spam detection.
It uses **SQLite** data base to store items list and history price record. And use Discord channel to send price dropped message.

### ✨ Functions
* 🕵️ **Stealth Mode**：Employing a disguised browser context to simulate human mouse movements and scrolling, thereby preventing detection as a bot by Amazon.
* 📊 **Track price**：Automatically schedule price checks for items in the list.
* 📉 **Price Droped Hint**：When the current price falls below your target price, an automatic notification will be sent.
* 💾 **Data Persistence**：Restarting the robot will not cause the list of monitored items to be lost.
* 📝 **Complete Log**：Automatically records operational logs (`bot.log`) to facilitate troubleshooting.

---

## 📸 Effect_Demonstration

### 1. Initialize and list items
![start](assets/demo_start.png)
![list](assets/demo_list.png)

### 2. Price dropped hint
![Price Alert](assets/demo_alert.png)

### 3. Add item
![add Item](assets/demo_add.png)

### 4. Delete item
![delete Item](assets/demo_delete.png)

### 5. Watch one item's price directly
![watch Item](assets/demo_watch.png)

### 6. Clear the list
![clear](assets/demo_clear.png)

### 7. Stop the bot but the browser still running
![stop](assets/demo_stop.png)

### 8. Shutdown this project
![shutdown](assets/demo_shutdown.png)
---

## 🛠️ Installation Guide

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Install Playwright
```bash
playwright install chromium
```

### 3. Clone project
```bash
git clone https://github.com/L./Amazon-Price-Bot.git
cd Amazon-Price-Bot
```

### 4. Environment Variable set up
Create a .env file and add the folowing:
```ini
#Discord bot's Token
DISCORD_TOKEN = your_DISCORD_BOT_TOKEN

# The channel you want to ask bot to sent message
SONY_PRICE_CHANNEL_ID = your_CHANNEL_ID
```
NOTE: Never upload the .env file to GitHub!

### 5. Start bot
```bash
python bot.py
```

### 6. About Discord's Instructions list
| Command | format | Instruction | Demo |
|:--- |:--- |:--- |:--- |
| **Add_item** | `!add <url> <target_price> <name>` |add a item in monitoring list |`!add https://amzn.to/xxx 150 SonyHeadphone` |
| **Start_project** | `!start` | Start background check task | `!start` |
| **Check_List** | `!list` | List the items in monitoring | `!list` |
| **Manually_Check** |`!watch <name>` | Pause background task, check the exact item you want | `!watch coffee_machine` |
| **Delete_item** |`!delete <index>` | Delete items recording the index in `!list` |`!delete 1` |
| **Stop_task** | `!stop` | Pause checking task but bot is still online | `!stop` |
| **Clear_list** | `!clear` | Delete all items in monitoring | `!clear` |
| **Shutdown_system** | `!shutdown` | Close bot project completely | `!shutdown`|
| **Change_price** | `!edit-price` | Change the target-price to new target-price | `!edit-price 3125 Nikon-z8` |