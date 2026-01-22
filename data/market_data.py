from binance.client import Client
import pandas as pd
import os
from dotenv import load_dotenv


load_dotenv()

#1. Creacion de el cliente


client = Client(
    os.getenv("BINANCE_API_KEY"),
    os.getenv("BINANCE_API_SECRET")
)

#2. Peticion a BTC-USDT en intervalos de 1 hora y con la informacion que queremos
def get_klines(symbol="BTCUSDT",interval=Client.KLINE_INTERVAL_1HOUR, limit=100):
    klines=client.get_klines(

     symbol=symbol,
     interval=interval,
     limit=limit   
    )

    df = pd.DataFrame(klines, columns=[
        "open_time","open","high","low","close","volume",
        "close_time","qav","num_trades",
        "taker_base_vol","taker_quote_vol","ignore"
    ])

    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = df[col].astype(float)

    
    df["open_time"] = pd.to_datetime(df["open_time"], unit="ms")
    df["close"] = df["close"].astype(float)

    return df[["open_time","open","high","low","close","volume"]]
