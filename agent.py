import os
import re
import json
import asyncio
from datetime import datetime
from openai import AsyncOpenAI
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

import hl_scraper # Import our new scraper!
import gold_price  # Gold valuation tool
import starling_balance  # Starling Bank API
import fixed_investments  # Fixed/annual investments
import bitcoin_price  # Bitcoin valuation tool

# We will use environment variables to keep your keys secure
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")

client = AsyncOpenAI(api_key=OPENAI_API_KEY)

# ---------------------------------------------------------------------------
# 1. Define Our Agent's Tools
# ---------------------------------------------------------------------------
def list_files_in_directory(directory_path: str) -> str:
    """Returns a list of files in the specified directory."""
    try:
        # Expand ~ to the user's home directory (e.g. ~/Documents)
        directory_path = os.path.expanduser(directory_path)
        files = os.listdir(directory_path)
        return json.dumps({"files": files})
    except Exception as e:
        return json.dumps({"error": str(e)})

def get_current_time() -> str:
    """Returns the current date and time on this machine."""
    return json.dumps({"datetime": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})

# Map tool names to the actual python functions
AVAILABLE_TOOLS = {
    "list_files_in_directory": list_files_in_directory,
    "get_current_time": get_current_time,
    "get_hargreaves_lansdown_balance": hl_scraper.get_hl_balance,
    "get_gold_valuation": gold_price.get_gold_valuation,
    "get_starling_balance": starling_balance.get_starling_balance,
    "get_fixed_investments": fixed_investments.get_fixed_investments,
    "get_bitcoin_valuation": bitcoin_price.get_bitcoin_valuation,
    "update_fixed_investment": fixed_investments.update_fixed_investment,
}

# The JSON schema describing our tools so the LLM knows how to use them
TOOLS_SCHEMA = [
    {
        "type": "function",
        "function": {
            "name": "list_files_in_directory",
            "description": "Lists all files and folders in a given directory path on the machine.",
            "parameters": {
                "type": "object",
                "properties": {
                    "directory_path": {
                        "type": "string",
                        "description": "The absolute or relative path to the directory (e.g., '.', '/tmp', '~/Documents').",
                    }
                },
                "required": ["directory_path"],
            },
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": "Gets the current date and time on the machine.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_hargreaves_lansdown_balance",
            "description": "Logs into the user's Hargreaves Lansdown account using Playwright, scrapes the dashboard, and returns the raw text so you can read the portfolio balances.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_gold_valuation",
            "description": "Fetches the current live gold spot price and calculates the total value of the user's 300 grams of physical gold in GBP (British Pounds). Returns the price per gram, price per troy ounce, and total portfolio value.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_starling_balance",
            "description": "Fetches the user's Starling Bank account balance using the official Starling API. Returns the cleared balance and effective balance in GBP.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_fixed_investments",
            "description": "Returns a list of the user's fixed investments (Plum, Tembo, Cash in safe, NS&I savings, Bank of Scotland) and their GBP values. These are updated roughly once a year. Also returns the total and the date they were last updated.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_bitcoin_valuation",
            "description": "Fetches the current live Bitcoin price in GBP and calculates the total value of the user's 0.06660418 BTC holding. Returns the price per BTC and the total portfolio value in British Pounds.",
            "parameters": {
                "type": "object",
                "properties": {},
            },
        }
    },
    {
        "type": "function",
        "function": {
            "name": "update_fixed_investment",
            "description": "Updates the GBP value of one of the user's fixed investments. Use this when the user wants to change the value of an investment like Plum, Tembo, Cash in safe, NS&I savings, or Bank of Scotland.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "The name of the investment to update (e.g. 'Plum', 'Bank of Scotland').",
                    },
                    "value_gbp": {
                        "type": "number",
                        "description": "The new value in GBP.",
                    }
                },
                "required": ["name", "value_gbp"],
            },
        }
    }
]

# ---------------------------------------------------------------------------
# 2a. Arithmetic helper — compute grand total from tool results
# ---------------------------------------------------------------------------
def _compute_grand_total(tool_results: list) -> float | None:
    """Parse tool-result JSON blobs and return the sum of all GBP values.

    Returns None if no finance tools were called (so we don't inject a
    spurious total when the user just asked for the time, etc.).
    """
    total = 0.0
    found_any = False

    for name, raw in tool_results:
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            data = None

        if name == "get_hargreaves_lansdown_balance":
            # HL returns raw page text — pull the first £ value we see
            # which is typically the total portfolio value at the top.
            # The raw text contains lines like "Total value\n£71,461.19"
            matches = re.findall(r"£([\d,]+\.?\d*)", raw)
            if matches:
                # Use the first prominent £ value (Total value)
                hl_val = float(matches[0].replace(",", ""))
                total += hl_val
                found_any = True
                print(f"[GRAND TOTAL] HL: £{hl_val:,.2f}")

        elif name == "get_gold_valuation" and data and "total_value_gbp" in data:
            total += data["total_value_gbp"]
            found_any = True
            print(f"[GRAND TOTAL] Gold: £{data['total_value_gbp']:,.2f}")

        elif name == "get_bitcoin_valuation" and data and "total_value_gbp" in data:
            total += data["total_value_gbp"]
            found_any = True
            print(f"[GRAND TOTAL] Bitcoin: £{data['total_value_gbp']:,.2f}")

        elif name == "get_starling_balance" and data and "accounts" in data:
            for acct in data["accounts"]:
                # Each account/space entry has either cleared_balance or balance
                val = acct.get("cleared_balance") or acct.get("balance", 0)
                total += val
                found_any = True
                print(f"[GRAND TOTAL] Starling ({acct.get('account_name', '?')}): £{val:,.2f}")

        elif name == "get_fixed_investments" and data and "investments" in data:
            for inv in data["investments"]:
                val = inv.get("value_gbp", 0)
                total += val
                found_any = True
                print(f"[GRAND TOTAL] Fixed ({inv.get('name', '?')}): £{val:,.2f}")

    if found_any:
        print(f"[GRAND TOTAL] ====> £{total:,.2f}")
        return round(total, 2)
    return None


# ---------------------------------------------------------------------------
# 2b. The "Brain" Logic (OpenAI Tool Calling Loop)
# ---------------------------------------------------------------------------
async def process_with_ai(user_message: str) -> str:
    """Sends the user's message to the LLM and handles any tool calls."""
    
    SYSTEM_PROMPT = (
        "You are Bill's personal finance assistant. You have access to tools that can "
        "fetch live investment data and fixed balances.\n\n"
        "When the user asks for their 'net worth', 'balance sheet', or 'all investments', "
        "you MUST call ALL of the following tools in parallel:\n"
        "  - get_hargreaves_lansdown_balance\n"
        "  - get_gold_valuation\n"
        "  - get_bitcoin_valuation\n"
        "  - get_starling_balance\n"
        "  - get_fixed_investments\n\n"
        "Then present the results as a clear itemised list with each investment name and "
        "its GBP value, followed by a GRAND TOTAL at the bottom. "
        "If any tool fails, still show the results from the tools that succeeded and "
        "note which ones failed.\n\n"
        "CRITICAL RULES for the itemised list:\n"
        "- For Starling, list EVERY account AND every Space (savings pot) as a separate line item. "
        "For example: 'Starling Personal Account: £X' and 'Starling - Rainy Day Space: £Y'.\n"
        "- For fixed investments, list each one individually (Plum, Tembo, etc.), not just the total.\n"
        "- EVERY item that contributes to the grand total MUST appear as its own line in the list. "
        "The displayed line items must add up exactly to the grand total.\n"
        "- Format currency values with commas and £ signs (e.g. £21,413).\n"
        "- Be concise but thorough."
    )

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_message}
    ]

    try:
        # Step 1: Send the message and our available tools to the AI
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            tools=TOOLS_SCHEMA,
            tool_choice="auto"
        )
        response_message = response.choices[0].message
        
        # Check if the AI decided to call a tool
        if response_message.tool_calls:
            # We must append the AI's request to use tools to our message list
            messages.append(response_message)
            
            # Step 2: Execute all requested tools concurrently for speed
            async def run_tool(tool_call):
                function_name = tool_call.function.name
                function_args = json.loads(tool_call.function.arguments)
                print(f"[TOOL USE] AI is calling: {function_name} with args: {function_args}")
                
                function_to_call = AVAILABLE_TOOLS.get(function_name)
                if function_to_call:
                    if asyncio.iscoroutinefunction(function_to_call):
                        result = await function_to_call(**function_args)
                    else:
                        # Run sync functions in a thread so they don't block each other
                        loop = asyncio.get_event_loop()
                        result = await loop.run_in_executor(None, lambda: function_to_call(**function_args))
                else:
                    result = json.dumps({"error": "Tool not found"})
                
                print(f"[TOOL RESULT] {function_name}: {result[:200]}")
                return tool_call, result

            # Run all tool calls concurrently
            results = await asyncio.gather(
                *[run_tool(tc) for tc in response_message.tool_calls],
                return_exceptions=True
            )

            # Append all tool results to the conversation
            tool_results_for_sum = []  # collect (name, response) for grand total
            for item in results:
                if isinstance(item, Exception):
                    continue
                tool_call, function_response = item
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "name": tool_call.function.name,
                    "content": function_response,
                })
                tool_results_for_sum.append((tool_call.function.name, function_response))

            # Step 2b: Compute the grand total programmatically so the LLM
            #          doesn't have to do arithmetic (it's bad at it!).
            grand_total = _compute_grand_total(tool_results_for_sum)
            if grand_total is not None:
                messages.append({
                    "role": "system",
                    "content": (
                        f"IMPORTANT — the mathematically correct GRAND TOTAL of every "
                        f"value listed above is exactly £{grand_total:,.2f}. "
                        f"You MUST use this number as the grand total. Do NOT "
                        f"attempt to re-calculate it yourself."
                    ),
                })

            # Step 3: Get a final response from the AI, now that it has the tool outputs
            second_response = await client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
            )
            return second_response.choices[0].message.content
        
        else:
            # The AI just replied normally without needing a tool
            return response_message.content

    except Exception as e:
        return f"Error connecting to OpenAI: {str(e)}"

# ---------------------------------------------------------------------------
# 3. Telegram Interface
# ---------------------------------------------------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send a message when the command /start is issued."""
    await update.message.reply_text("Hello! I am your personal OpenClaw mini-clone. I'm connected to your Mac. Try asking me something like 'What files are on my Desktop?'")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle incoming user messages from Telegram."""
    user_text = update.message.text
    print(f"\n[USER] {user_text}")
    
    # Show a typing indicator in Telegram while the AI thinks
    await update.message.chat.send_action(action="typing")
    
    # Process the message
    ai_response = await process_with_ai(user_text)
    
    print(f"[AI] {ai_response}")
    await update.message.reply_text(ai_response)

def main() -> None:
    """Start the bot."""
    if not TELEGRAM_BOT_TOKEN or not OPENAI_API_KEY:
        print("Error: Please set both TELEGRAM_BOT_TOKEN and OPENAI_API_KEY environment variables.")
        print("Example: export OPENAI_API_KEY='your-key' TELEGRAM_BOT_TOKEN='your-bot-token'")
        return

    # Initialize the Telegram App
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    # Define how to handle incoming Telegram requests
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("Bot is starting! Give it a second...\nSend it a message on Telegram!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
