from data.market_data import get_klines

if __name__ == "__main__":
    df = get_klines()
    print(df.tail())