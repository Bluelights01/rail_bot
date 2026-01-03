from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
import requests
import os
from dotenv import load_dotenv
# -------------------------------
# Configuration
# -------------------------------
load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")
RAILRADAR_API_KEY = os.getenv("RAIL_RADAR_KEY")
# -------------------------------
# RailRadar Train Schedule API
# -------------------------------
def get_train_schedule(train_number, api_key):
    url = f"https://api.railradar.in/api/v1/trains/{train_number}"
    headers = {"X-API-Key": api_key}

    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Error fetching train schedule: {e}")
        return None
async def send_train_schedule(update, context, schedule):
    text = format_train_schedule(schedule)
    MAX_LEN = 4000

    if len(text) <= MAX_LEN:
        await update.message.reply_text(text)
    else:
        # Split by lines
        lines = text.split("\n")
        chunk = ""
        for line in lines:
            if len(chunk) + len(line) + 1 > MAX_LEN:
                await update.message.reply_text(chunk)
                chunk = ""
            chunk += line + "\n"
        if chunk:
            await update.message.reply_text(chunk)
def format_train_schedule(schedule):
    if not schedule or "success" not in schedule or not schedule["success"]:
        return "❌ No schedule found for this train."

    train_info = schedule["data"]["train"]
    route = schedule["data"].get("route", [])

    train_number = train_info.get("trainNumber", "Unknown")
    train_name = train_info.get("trainName", "Unknown")
    from_station = train_info.get("sourceStationName", train_info.get("sourceStationCode", "Unknown"))
    to_station = train_info.get("destinationStationName", train_info.get("destinationStationCode", "Unknown"))

    text = f"🚆 {train_name} ({train_number})\n📍 {from_station} → {to_station}\n"
    text += f"🛤 Total Halts: {train_info.get('totalHalts','-')} | Distance: {train_info.get('distanceKm','-')} km\n"
    text += f"⏱ Travel Time: {train_info.get('travelTimeMinutes','-')} mins\n\n"

    def minutes_to_time(minutes):
        if minutes is None:
            return "--:--"
        hours = minutes // 60
        mins = minutes % 60
        return f"{hours:02d}:{mins:02d}"

    for stop in route:
        arr = stop.get("scheduledArrival")
        dep = stop.get("scheduledDeparture")
        if arr is not None and dep is not None and arr == dep:
            continue  # skip non-halt stops

        station = stop.get("stationName", stop.get("stationCode", ""))
        arr_str = minutes_to_time(arr)
        dep_str = minutes_to_time(dep)
        platform = stop.get("platform", "-")

        text += f"Stop: {station}\nArrival: {arr_str}\nDeparture: {dep_str}\nPlatform: {platform}\n---\n"

    return text




# -------------------------------
# PNR API
# -------------------------------
async def get_pnr_status(pnr: str):
    url = f"http://pnrapi.dfth.in/pnr/{pnr}"

    try:
        response = requests.get(url, timeout=10)
        data = response.json()

        if data.get("status") != "OK":
            return "❌ Invalid PNR or data not available"

        # Format passenger info nicely
        info = data.get("data", {})
        train = info.get("train_name", info.get("train_number", "Unknown"))
        doj = info.get("doj", "-")
        passengers = info.get("passengers", [])

        text = f"🚆 Train: {train}\n📅 Date of Journey: {doj}\n\nPassenger Status:\n"
        for p in passengers:
            no = p.get("no", "-")
            booking = p.get("booking_status", "-")
            current = p.get("current_status", "-")
            text += f"• Passenger {no}: {booking} → {current}\n"

        return text

    except requests.exceptions.RequestException as e:
        return f"Network error: {e}"

# -------------------------------
# /start Command
# -------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        ["🚆 Check PNR Status"],
        ["📅 Train Schedule"]
    ]
    reply_markup = ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=False
    )
    await update.message.reply_text(
        "Welcome! Please choose an option 👇",
        reply_markup=reply_markup
    )

# -------------------------------
# Handle Text Messages
# -------------------------------
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    user_state = context.user_data.get("state")

    # -------------------------
    # User selected Check PNR
    # -------------------------
    if text == "🚆 Check PNR Status":
        context.user_data["state"] = "WAITING_FOR_PNR"
        await update.message.reply_text(
            "Please enter your 10-digit PNR number:",
            reply_markup=ReplyKeyboardRemove()
        )
        return

    # -------------------------
    # User selected Train Schedule
    # -------------------------
    if text == "📅 Train Schedule":
        context.user_data["state"] = "WAITING_FOR_TRAIN_NUMBER"
        await update.message.reply_text(
            "Please enter the train number:",
            reply_markup=ReplyKeyboardRemove()
        )
        return

    # -------------------------
    # Handle PNR input
    # -------------------------
    if user_state == "WAITING_FOR_PNR":
        if len(text) == 10 and text.isdigit():
            pnr_data = await get_pnr_status(text)
            await update.message.reply_text(pnr_data)
        else:
            await update.message.reply_text("❌ Invalid PNR. Please enter a 10-digit number.")
        context.user_data["state"] = None
        return

    # -------------------------
    # Handle Train Schedule input
    # -------------------------
    if user_state == "WAITING_FOR_TRAIN_NUMBER":
        if text.isdigit():
            schedule_data = get_train_schedule(text, RAILRADAR_API_KEY)
            if schedule_data:
                await send_train_schedule(update, context, schedule_data)
            else:
                await update.message.reply_text("❌ Could not fetch train schedule.")
        else:
            await update.message.reply_text("❌ Invalid train number. Please enter digits only.")
        context.user_data["state"] = None
        return

    # -------------------------
    # Unknown input
    # -------------------------
    await update.message.reply_text("❌ Please choose an option from the menu or type /start")

# -------------------------------
# Main Bot Setup
# -------------------------------
app = ApplicationBuilder().token(TOKEN).build()

app.add_handler(CommandHandler("start", start))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

app.run_polling()
