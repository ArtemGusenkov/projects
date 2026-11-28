import requests
import pandas as pd
from langchain.tools import tool
from datetime import date, timedelta
import truststore

truststore.inject_into_ssl()

def request_stocks_info(ticker: str, interval:int, start_date: str, end_date:str) -> pd.DataFrame:
    url = f'https://iss.moex.com/iss/engines/stock/markets/shares/securities/{ticker}/candles.json'

    params = {
            'from': start_date,
            'till': end_date,
            'interval': interval
        }
    response = requests.get(url, params=params)
    data = response.json()
    candles_data = data['candles']
    df = pd.DataFrame(candles_data['data'], columns=candles_data['columns'])
    numeric_cols = ['open', 'close', 'high', 'low', 'value', 'volume']
    df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric)
    df['begin'] = pd.to_datetime(df['begin'])

    return df

# @tool
# def web_search():
#     pass

@tool
def get_today_date():
    '''
    функция для получения даты текущего дня в формате YYYY-MM-DD
    '''
    today = date.today().isoformat()
    return today


@tool
def get_custom_date(n_days:int):
    '''
    функция для получения даты отсчитывая несколько дней назад от текущей даты в формате YYYY-MM-DD
    входные данные:  
        - n_days: промежуток времени в днях который нужно отсчитать от заданой даты 
    выходные данные:
                str
    '''
    today = date.today()
    past_date = (today - timedelta(days=n_days)).isoformat()
    return past_date


@tool
def simple_stock_price(ticker: str, interval:int, start_date: str, end_date:str) -> str:
    '''
    функция для получения данных котировок акции с перезанным тикером   
    входные данные:  
        - ticker: тикер акции  
        - interval: интервал свечей (24 = 1 день, 7 = 1 неделя, 31 = 1 месяц)  
        - start_date: дата начала данных в формате 'YYYY-MM-DD'   
        - end_date: дата конца данных в формате 'YYYY-MM-DD'   
    выходные данные:
        str
    '''

    print(f'{ticker}, {interval}, {start_date}, {end_date}')
    df = request_stocks_info(ticker, interval, start_date, end_date)
    if df.empty:
        return 'свечи не найдены'

    return (
        f'''
        тикер: {ticker}  
        начало последней полученной свечи: {df['begin']}   
        последняя цена закрытия: {df['close']}
        максимальное значение цены: {df['high']}
        минимальное значение цены: {df['low']}  
        '''
    )

@tool
def mean_stock_price(ticker: str, interval:int, start_date: str, end_date:str) -> str:
    '''
    функция для рассчета среднего арифметического цены закрытия полученных свечей
    входные данные:  
        - ticker: тикер акции  
        - interval: интервал свечей (24 = 1 день, 7 = 1 неделя, 31 = 1 месяц)  
        - start_date: дата начала данных в формате 'YYYY-MM-DD'   
        - end_date: дата конца данных в формате 'YYYY-MM-DD'
    даты: YYYY-MM-DD. Интервал 24 соответствует дневным свечам
    '''
    df = request_stocks_info(ticker, interval, start_date, end_date)
    if df.empty:
        return 'свечи не найдены'
    res = df['close'].mean()
    # mean_price = df['close'].mean()
    return (
        f'''
        тикер: {ticker}  
        среднее цена полученных свечей: {res:.2f}  
        количество свечей: {len(df)}  
        '''
    )


def load_traded_shares():
    lst_dfs = []
    start = 0
    with requests.Session() as session:
        while True:
            response = session.get(
                "https://iss.moex.com/iss/securities.json",
                params={
                    "engine": "stock",
                    "market": "shares",
                    "group": "stock_shares",
                    "is_trading": 1,
                    "start": start,
                    "limit": 100,
                    "iss.meta": "off",
                    "iss.only": "securities"
                }
            )
            response.raise_for_status()
            data = response.json()["securities"]
            df_i = pd.DataFrame(data["data"], columns=data["columns"])
            if df_i.empty:
                break
            lst_dfs.append(df_i)
            start += len(df_i)

    df = pd.concat(lst_dfs, ignore_index=True)
    cond_1 = df["type"].isin(["common_share", "preferred_share"])
    cond_2 = df["is_traded"]==1
    mask = cond_1 & cond_2
    df = df.loc[mask].reset_index(drop=True)
    return df

def find_similar_stocks(usr_ticker: str) :
    tickers = load_traded_shares()['secid'].values.tolist()
    usr_ticker = usr_ticker.strip().upper()
    similar_stks = [i for i in tickers if i.startswith(usr_ticker)]
    return similar_stks
