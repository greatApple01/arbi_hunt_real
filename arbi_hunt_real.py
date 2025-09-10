import ccxt
import time
import logging
import telebot
import os
import threading

# ========== CONFIG ==========
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "8048962279:AAGio1tfg84F15S2DojR_YtYh9bkmTfU1oQ")
CHAT_ID = os.getenv("CHAT_ID", "935195242")

bot = telebot.TeleBot(TELEGRAM_TOKEN, parse_mode="Markdown")

# Pairs aad rabto inaad hubiso
pairs_to_check = [
    'SOV/USDT', 'LIKE/USDT', 'GMEE/USDT', 'BCCOIN/USDT', 'PIN/USDT', 'XRP/USDT', 'ADA/USDT', 'SOL/USDT',
    'AVAX/USDT', 'DOT/USDT', 'LINK/USDT', 'UNI/USDT', 'LTC/USDT', 'TRX/USDT', 'XLM/USDT', 'ATOM/USDT',
    'ALGO/USDT', 'FIL/USDT', 'XTZ/USDT', 'VET/USDT', 'ICP/USDT', 'SHIB/USDT', 'DOGE/USDT', 'FLOKI/USDT',
    'PEPE/USDT', 'WIF/USDT', 'BONK/USDT', 'ORDI/USDT', 'SUI/USDT', 'APT/USDT', 'SRI/USDT', 'TIA/USDT',
    'PYTH/USDT', 'JTO/USDT', 'ONDO/USDT', 'WLD/USDT', 'STRK/USDT', 'DYM/USDT', 'MANTA/USDT', 'NEAR/USDT',
    'IMX/USDT', 'ARB/USDT', 'OP/USDT', 'CRV/USDT', 'GRT/USDT', 'SNX/USDT', 'REN/USDT', 'FET/USDT',
    'INJ/USDT', 'CELO/USDT', 'RDNT/USDT', 'STORJ/USDT', 'MINA/USDT', 'KAS/USDT', 'LPT/USDT', 'KDA/USDT',
    'ANKR/USDT', 'MASK/USDT', 'ENJ/USDT', 'CHZ/USDT', 'FLOW/USDT', 'NEO/USDT', 'QTUM/USDT', 'IOST/USDT',
    'PHA/USDT', 'AR/USDT', 'BLUR/USDT', 'HOOK/USDT', 'GALA/USDT', 'AXS/USDT', 'MANA/USDT', 'SAND/USDT',
    'EGLD/USDT', 'TET/USDT', 'TON/USDT', 'TURBO/USDT', 'EVER/USDT', 'MEME/USDT', 'REKTCOIN/USDT',
    'CTA/USDT', 'BST/USDT', 'SPX/USDT', 'ISLM/USDT', 'IVPAY/USDT', 'LIFE/USDT', 'FURY/USDT', 'VSC/USDT',
    'MGT/USDT', 'DCK/USDT', 'HGPT/USDT', 'PORK/USDT', 'KAR/USDT', 'TRADE/USDT', 'CHO/USDT', 'GMMT/USDT',
    'BRN/USDT', 'TSUGT/USDT', 'FRED/USDT', 'GAMESTOP/USDT', 'PAW/USDT', 'HAT/USDT', 'GFI/USDT',
    'SUIP/USDT', 'DKS/USDT', 'BARSIK/USDT', 'GXE/USDT', 'CANTO/USDT', 'ANDYETH/USDT', 'MONG/USDT',
    'ARCA/USDT', 'RBC/USDT', 'USDM/USDT', 'ARRR/USDT', 'SNPT/USDT', 'MEW/USDT', 'EUL/USDT',
    'APE/USDT', 'BRAWL/USDT'
]

TRADE_AMOUNT_USDT = 10
PROFIT_THRESHOLD = 0.02  # 2% spread
WITHDRAWAL_FEE = 1       # fixed $1 withdrawal cost
AUTO_TRADE = False       # default OFF

# ========== LOGGING ==========
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()]
)

# ========== SETUP ==========
gate = ccxt.gateio({
    "apiKey": os.getenv("GATE_API_KEY", ""),
    "secret": os.getenv("GATE_SECRET", "")
})

mexc = ccxt.mexc({
    "apiKey": os.getenv("MEXC_API_KEY", ""),
    "secret": os.getenv("MEXC_SECRET", "")
})

logging.info("⏳ Loading markets...")
gate.load_markets()
mexc.load_markets()

# Common pairs only
gate_symbols = set(gate.symbols)
mexc_symbols = set(mexc.symbols)
common_pairs = [pair for pair in pairs_to_check if pair in gate_symbols and pair in mexc_symbols]

logging.info(f"✅ Found {len(common_pairs)} tradable pairs in both Gate.io & MEXC")

# ========== FILTER ==========
def check_liquidity(exchange, pair, price, trade_amount_usdt):
    orderbook = exchange.fetch_order_book(pair)
    spread = (orderbook['asks'][0][0] - orderbook['bids'][0][0]) / orderbook['asks'][0][0]
    if spread > 0.005:
        return False, f"❌ Wide spread {pair} on {exchange.id}"

    top_ask = orderbook['asks'][0][0]
    slippage = (top_ask - price) / price
    if slippage > 0.005:
        return False, f"❌ High slippage {pair} on {exchange.id}"

    depth_volume = sum([o[1] for o in orderbook['asks'] if o[0] <= price * 1.01])
    liquidity_score = depth_volume * price
    if liquidity_score < trade_amount_usdt:
        return False, f"❌ Low liquidity {pair} on {exchange.id} (${liquidity_score:.2f})"

    return True, "ok"

def filter_arbitrage_opportunity(pair, gate, mexc, trade_amount_usdt=TRADE_AMOUNT_USDT, profit_threshold=PROFIT_THRESHOLD):
    try:
        gate_ticker = gate.fetch_ticker(pair)
        mexc_ticker = mexc.fetch_ticker(pair)

        gate_price = gate_ticker['ask']
        mexc_price = mexc_ticker['bid']
        spread = (mexc_price - gate_price) / gate_price

        # Hubi liquidity labada exchange
        ok_gate, reason_gate = check_liquidity(gate, pair, gate_price, trade_amount_usdt)
        if not ok_gate:
            return None, reason_gate
        ok_mexc, reason_mexc = check_liquidity(mexc, pair, mexc_price, trade_amount_usdt)
        if not ok_mexc:
            return None, reason_mexc

        # Profit Calculation
        trading_fee = trade_amount_usdt * 0.001
        coin_amount = trade_amount_usdt / gate_price
        net_profit = (mexc_price - gate_price) * coin_amount - trading_fee - WITHDRAWAL_FEE

        if spread > profit_threshold and net_profit > 0:
            message = (
                f"🚀 *Arbitrage Opportunity!*\n"
                f"Pair: `{pair}`\n"
                f"Buy Gate: `{gate_price:.6f}`\n"
                f"Sell MEXC: `{mexc_price:.6f}`\n"
                f"Spread: `{spread:.2%}`\n"
                f"Net Profit: `${net_profit:.2f}`\n"
                f"AUTO_TRADE: `{AUTO_TRADE}`"
            )

            # Haddii auto trade ON yahay → fuli trade
            if AUTO_TRADE:
                try:
                    gate.create_market_buy_order(pair, coin_amount)
                    mexc.create_market_sell_order(pair, coin_amount)
                    logging.info(f"✅ Auto trade done for {pair}")
                except Exception as e:
                    logging.error(f"Trade execution error {pair}: {e}")
                    return None, f"Trade error {pair}: {e}"

            return message, None
        else:
            return None, f"No viable arbitrage for {pair}, spread {spread:.2%}, net ${net_profit:.2f}"

    except Exception as e:
        return None, f"❌ Error with {pair}: {e}"

# ========== LOOP ==========
def scanner():
    logging.info("🚀 Arbitrage Scanner started...")
    while True:
        for pair in common_pairs:
            message, reason = filter_arbitrage_opportunity(pair, gate, mexc)
            if message:
                try:
                    bot.send_message(CHAT_ID, message)
                    logging.info(message)
                except Exception as e:
                    logging.error(f"Telegram error: {e}")
            else:
                logging.info(reason)
        time.sleep(10)

# ========== TELEGRAM COMMANDS ==========
@bot.message_handler(commands=["start"])
def start_trade(msg):
    global AUTO_TRADE
    AUTO_TRADE = True
    bot.send_message(CHAT_ID, "▶️ Auto trading *ENABLED*.")

@bot.message_handler(commands=["stop"])
def stop_trade(msg):
    global AUTO_TRADE
    AUTO_TRADE = False
    bot.send_message(CHAT_ID, "⏹ Auto trading *DISABLED*.")

@bot.message_handler(commands=["status"])
def status(msg):
    bot.send_message(
        CHAT_ID,
        f"🤖 *Bot Status*\nAUTO_TRADE: `{AUTO_TRADE}`\nTrade Amount: `${TRADE_AMOUNT_USDT}`"
    )

# ========== RUN ==========
if __name__ == "__main__":
    threading.Thread(target=scanner, daemon=True).start()
    bot.polling(none_stop=True)
