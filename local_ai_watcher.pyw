import discord
from discord.ext import commands, tasks
from openai import OpenAI
import json
import os
import asyncio
import time
from datetime import datetime
from dotenv import load_dotenv 

# --- SELENIUM IMPORTS (You were missing these!) ---
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# --- LOAD SECRETS ---
load_dotenv()

# ================= CONFIGURATION =================
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
USERNAME = os.getenv("SCHOOL_USER")
PASSWORD = os.getenv("SCHOOL_PASSWORD")

# School Config
TARGET_URL = "https://elearn.hkct.edu.hk/ultra/calendar"
LOGIN_URL = "https://login.microsoftonline.com/"
CHECK_INTERVAL_MINUTES = 60

# Local AI Config
LOCAL_MODEL_NAME = "gpt-oss:20b"
OLLAMA_API_URL = "http://localhost:11434/v1"

TODO_FILE = "todo_list.json"
# =================================================

# --- SETUP LOCAL AI CLIENT ---
client = OpenAI(
    base_url=OLLAMA_API_URL,
    api_key="ollama",
)

# --- SETUP DISCORD BOT ---
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

# --- DATABASE FUNCTIONS ---
def load_todo():
    if os.path.exists(TODO_FILE):
        with open(TODO_FILE, "r") as f:
            return json.load(f)
    return []

def save_todo(todo_list):
    with open(TODO_FILE, "w") as f:
        json.dump(todo_list, f, indent=4)

def add_task_to_db(task_text, source="Manual"):
    todos = load_todo()
    new_task = {
        "task": task_text,
        "date_added": str(datetime.now().date()),
        "source": source,
        "status": "pending"
    }
    todos.append(new_task)
    save_todo(todos)

# --- PRODUCTION SCRAPER FUNCTION (No more "Press Enter to close") ---
def run_scraper():
    print("[Scraper] Waking up...")
    
    # Try up to 2 times automatically
    for attempt in range(1, 3): 
        chrome_options = Options()
        # chrome_options.add_argument("--headless") # Keep commented out if you want to see it work
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--window-size=1920,1080")
        
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
        
        try:
            print(f"[Scraper] Attempt {attempt} Started...")
            
            # 1. Login
            driver.get(LOGIN_URL)
            wait = WebDriverWait(driver, 20)
            
            # Wait for email box
            time.sleep(2) 
            email_box = wait.until(EC.element_to_be_clickable((By.ID, "i0116")))
            email_box.clear()
            email_box.send_keys(USERNAME)
            driver.find_element(By.ID, "idSIButton9").click()
            
            # Wait for Password Box
            time.sleep(2) 
            pass_box = wait.until(EC.element_to_be_clickable((By.ID, "i0118")))
            pass_box.send_keys(PASSWORD)
            driver.find_element(By.ID, "idSIButton9").click()
            
            # Handle "Stay Signed In"
            try:
                wait.until(EC.element_to_be_clickable((By.ID, "idSIButton9"))).click()
            except: pass
            
            # 2. Go to Target
            driver.get(TARGET_URL)
            time.sleep(5) 
            
            # 3. Find and Click "Due Dates"
            due_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//*[contains(text(), 'Due Dates')]")))
            due_btn.click()
            
            print("[Scraper] Clicked! Reading text...")
            time.sleep(5) 
            
            body_text = driver.find_element(By.TAG_NAME, "body").text
            
            print("[Scraper] Success!")
            driver.quit()
            return body_text

        except Exception as e:
            print(f"[Scraper] Attempt {attempt} failed: {e}")
            driver.quit() # Close browser automatically on fail
            time.sleep(5) # Wait before retry

    return None

# --- LOCAL AI ANALYSIS ---
async def analyze_with_local_ai(scraped_text):
    """Sends text to your local PC brain."""
    prompt = f"""
    Context: You are a helpful assistant reading a school calendar.
    Data:
    {scraped_text[:2000]} 
    (Note: Text truncated to fit context window if needed)

    Task: extract any homework, tests, or deadlines.
    Format: Return ONLY a clean summary sentence. If nothing new, say "None".
    """
    
    response = client.chat.completions.create(
        model=LOCAL_MODEL_NAME, # Updated to use Variable
        messages=[{"role": "user", "content": prompt}]
    )
    return response.choices[0].message.content.strip()

def delete_task_by_keyword(keyword):
    """Finds tasks matching a keyword and deletes them."""
    todos = load_todo()
    initial_count = len(todos)
    # Keep tasks that DO NOT match the keyword (case insensitive)
    new_todos = [t for t in todos if keyword.lower() not in t['task'].lower()]
    
    if len(new_todos) < initial_count:
        save_todo(new_todos)
        return True  # We deleted something
    return False     # We found nothing

# --- BOT COMMANDS ---
@bot.event
async def on_ready():
    print(f'Logged in as {bot.user}')
    school_monitor_loop.start()

@bot.command()
async def todo(ctx):
    todos = load_todo()
    if not todos:
        await ctx.send("📝 List is empty.")
        return
    msg = "**Your To-Do List:**\n"
    for i, item in enumerate(todos):
        msg += f"{i+1}. {item['task']} *({item['source']})*\n"
    await ctx.send(msg)

@bot.command()
async def add(ctx, *, task):
    """Manually add a task."""
    try:
        response = client.chat.completions.create(
            model=LOCAL_MODEL_NAME,
            messages=[{"role": "user", "content": f"Summarize this task briefly: {task}"}]
        )
        clean_task = response.choices[0].message.content.strip()
    except:
        clean_task = task 

    add_task_to_db(clean_task, source="User")
    await ctx.send(f"✅ Added: {clean_task}")

@bot.command()
async def chat(ctx, *, user_message):
    """Talk to the AI (Now can ADD and DELETE!)"""
    async with ctx.typing():
        
        # 1. LOAD DATA
        todos = load_todo()
        if todos:
            task_list_text = "\n".join([f"- {t['task']} (Source: {t['source']})" for t in todos])
        else:
            task_list_text = "The to-do list is currently empty."

        # 2. THE AGENT PROMPT (Now with DELETE instructions)
        system_prompt = f"""
        You are a smart assistant for a Cybersecurity student.
        
        CURRENT TO-DO LIST:
        {task_list_text}
        
        TOOLS:
        1. IF user wants to ADD a task:
           Reply: ACTION: ADD | [Task Text]
        
        2. IF user wants to DELETE/CLEAR/REMOVE a task:
           Reply: ACTION: DELETE | [Short Keyword matching the task]
           (Example: User says "remove the milk", you reply "ACTION: DELETE | milk")
        
        3. IF user asks a question, just answer normally.
        
        Be concise.
        """
        
        full_prompt = f"{system_prompt}\nUser: {user_message}\nAssistant:"
        
        try:
            # 3. GET THE AI'S REPLY
            response = client.chat.completions.create(
                model=LOCAL_MODEL_NAME,
                messages=[{"role": "user", "content": full_prompt}]
            )
            reply = response.choices[0].message.content.strip()
            
            # 4. CHECK FOR SECRET CODES
            if "ACTION: ADD |" in reply:
                task_part = reply.split("|")[1].strip()
                add_task_to_db(task_part, source="Chat-Agent")
                await ctx.reply(f"🤖 **Action:** Added '{task_part}' to your list.")
            
            elif "ACTION: DELETE |" in reply:
                keyword = reply.split("|")[1].strip()
                success = delete_task_by_keyword(keyword)
                if success:
                    await ctx.reply(f"🗑️ **Action:** Deleted tasks containing '{keyword}'.")
                else:
                    await ctx.reply(f"⚠️ **Error:** I tried to delete '{keyword}', but I couldn't find it in the list.")
            
            else:
                # Normal chat
                await ctx.reply(reply)
            
        except Exception as e:
            await ctx.send(f"Error: {e}")

@tasks.loop(minutes=CHECK_INTERVAL_MINUTES)
async def school_monitor_loop():
    print("[Loop] Running check...")
    scraped_text = await asyncio.to_thread(run_scraper)
    
    if scraped_text:
        if os.path.exists("last_scrape.txt"):
            with open("last_scrape.txt", "r", encoding="utf-8") as f: last_text = f.read()
        else: last_text = ""

        if scraped_text != last_text:
            print("[Loop] Change detected! Processing with Local AI...")
            summary = await analyze_with_local_ai(scraped_text)
            
            if "None" not in summary:
                add_task_to_db(summary, source="Auto-Detected")
                print(f"New Task: {summary}")
            
            with open("last_scrape.txt", "w", encoding="utf-8") as f: f.write(scraped_text)
        else:
            print("[Loop] No changes.")

bot.run(DISCORD_TOKEN)