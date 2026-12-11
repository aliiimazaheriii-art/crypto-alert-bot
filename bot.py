import os
import urllib.request
import urllib.parse
import json
import math

SYMBOLS = {
    "BTC": "BTCUSDT",
    "ETH": "ETHUSDT",
    "SOL": "SOLUSDT",
}

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()


def fetch_klines(symbol, interval, limit=250):
    url = (
        f"https://api.binance.com/api/v3/klines"
        f"?symbol={symbol}&interval={interval}&limit={limit}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    candles = []
    for row in data:
        candles.append({
            "open": float(row[1]),
            "high": float(row[2]),
            "low": float(row[3]),
            "close": float(row[4]),
        })
    return candles


def calc_ema(values, period):
    if len(values) < period:
        return []
    k = 2.0 / (period + 1)
    ema = [sum(values[:period]) / period]
    for price in values[period:]:
        ema.append(price * k + ema[-1] * (1 - k))
    return ema


def calc_rsi(closes, period=14):
    if len(closes) <= period:
        return None
    gains = []
    losses = []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


def analyze_1d(candles_1d):
    closes = [c["close"] for c in candles_1d]
    ema_50 = calc_ema(closes, 50)
    ema_200 = calc_ema(closes, 200)
    rsi = calc_rsi(closes, 14)
    if not ema_50 or not ema_200 or rsi is None:
        return "NEUTRAL", rsi, closes[-1]
    price = closes[-1]
    e50 = ema_50[-1]
    e200 = ema_200[-1]
    if price > e50 > e200 and rsi >= 50:
        trend = "BULLISH"
    elif price < e50 < e200 and rsi <= 50:
        trend = "BEARISH"
    else:
        trend = "NEUTRAL"
    return trend, rsi, price


def analyze_4h(candles_4h, trend):
    recent = candles_4h[-60:]
    swing_high = max(c["high"] for c in recent)
    swing_low = min(c["low"] for c in recent)
    current_price = candles_4h[-1]["close"]
    diff = swing_high - swing_low
    if diff <= 0:
        return False, None, None

    if trend == "BULLISH":
        fib_618 = swing_high - 0.618 * diff
        fib_786 = swing_high - 0.786 * diff
        zone_low = min(fib_618, fib_786) * 0.995
        zone_high = max(fib_618, fib_786) * 1.005
        in_zone = zone_low <= current_price <= zone_high
        return in_zone, zone_low, zone_high

    if trend == "BEARISH":
        fib_618 = swing_low + 0.618 * diff
        fib_786 = swing_low + 0.786 * diff
        zone_low = min(fib_618, fib_786) * 0.995
        zone_high = max(fib_618, fib_786) * 1.005
        in_zone = zone_low <= current_price <= zone_high
        return in_zone, zone_low, zone_high

    return False, None, None


def send_telegram(text):
    if not BOT_TOKEN or not CHAT_ID:
        print("Telegram secrets not set. Message:")
        print(text)
        return
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": text,
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload)
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def main():
    alerts = []
    for name, symbol in SYMBOLS.items():
        try:
            c_1d = fetch_klines(symbol, "1d", limit=250)
            c_4h = fetch_klines(symbol, "4h", limit=120)
            trend, rsi, price_1d = analyze_1d(c_1d)
            triggered, z_low, z_high = analyze_4h(c_4h, trend)
            price_4h = c_4h[-1]["close"]
            rsi_str = f"{rsi:.1f}" if rsi is not None else "N/A"
            print(f"{name}: 1D={trend}, RSI={rsi_str}, 4H_Price={price_4h}, Alert={triggered}")
            if triggered:
                alerts.append(
                    f"{name} ({trend})\n"
                    f"4H Price: {price_4h:.4f}\n"
                    f"1D RSI: {rsi_str}\n"
                    f"4H Fib Zone: {z_low:.4f} - {z_high:.4f}"
                )
        except Exception as e:
            print(f"Error on {name}: {e}")

    if alerts:
        msg = "Crypto Alert Bot Signal:\n\n" + "\n\n".join(alerts)
        send_telegram(msg)
    else:
        print("No new setup on BTC, ETH, SOL.")


if __name__ == "__main__":
    main()

