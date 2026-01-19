# 🛡️ HKCT Local AI Assistant

**A privacy-first, context-aware school assistant running entirely on localhost.**

This project automates my daily academic workflow by scraping school blackboards, analyzing assignments using a local Large Language Model (Ollama), and syncing everything to a custom Discord Bot.

### ✨ Built with Vibe Coding
This project embraces the **"Vibe Coding"** methodology. By leveraging AI as a pair programmer, I focused on high-level architecture, security logic, and system integration, while using AI to accelerate the implementation of boilerplate code. The result is a complex, multi-agent system built in record time.

### 🚀 Key Features
* **🧠 Local Brain:** Uses a 20B parameter model (via Ollama) to process data locally—zero data leaves my network.
* **👀 Automated Watcher:** Selenium scraper detects new homework on the HKCT portal instantly.
* **💬 Context-Aware Chat:** The Discord bot "reads" my to-do list before answering, providing personalized advice based on my actual workload.
* **🔒 Secure Architecture:** Credentials managed via `.env` variables; fully open-source compatible.

### 🛠️ Tech Stack
* **Language:** Python 3.x
* **AI Engine:** Ollama (Local Llama/GPT models)
* **Automation:** Selenium WebDriver
* **Interface:** Discord.py
