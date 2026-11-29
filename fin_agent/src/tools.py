import requests
import pandas as pd
from langchain.tools import tool
from datetime import date, timedelta
import truststore

truststore.inject_into_ssl()

BASE_ISS = "https://iss.moex.com/iss"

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


@tool
def find_company_bonds(company_name: str) -> str:
    """
    функция для поиска облигаций одной компании\эмитента
    входные данные:  
        - company_name: навзавние компании
    выходные данные:
        - список названий облигаций компании
    """
    company_name = company_name.lower()
    company_name = company_name.split(',')
    answ = []
    for i in company_name:
        df = load_bonds_info()
        names = df["emitent_title"].str.lower().fillna("").astype(str)
        bonds_list = df.loc[names.str.contains(i, regex=False)]
        bond_names = bonds_list['shortname'].values.tolist()
        answ.extend(bond_names)
    answ = ', '.join(answ)
    return answ


def moex_get_request(session, url: str, end_point: str, params: dict) -> pd.DataFrame:
    """
    базовый запрос к iss московской биржи
    """
    lst_dfs = []
    start = 0
    while True:
        response = session.get(url, params={**params, 'start': start}, timeout=30)
        response.raise_for_status()
        data = response.json()[end_point]
        df = pd.DataFrame(data["data"], columns=data["columns"])
        if df.empty:
            break
        lst_dfs.append(df)
        start += len(df)
    return pd.concat(lst_dfs, ignore_index=True) 


def request_stocks_info(ticker: str, interval:int, start_date: str, end_date:str) -> pd.DataFrame:
    """
    свечные данные переданного тикера акций
    """
    ticker = ticker.strip().upper()
    url = f'{BASE_ISS}/engines/stock/markets/shares/securities/{ticker}/candles.json'
    params = {
            'from': start_date,
            'till': end_date,
            'interval': interval
        }
    numeric_cols = ['open', 'close', 'high', 'low', 'value', 'volume']
    with requests.Session() as session:
        df = moex_get_request(session, url, "candles", params)
    df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric)

    return df


def load_bonds_info() -> pd.DataFrame:
    """
    каталог торгуемых облигаций
    """
    with requests.Session() as session:
        params = {
            "group_by": "group", 
            "group_by_filter": "stock_bonds",
            "limit": 100, 
            "iss.meta": "off", 
            "iss.only": "securities",
            'is_trading': 1,
        }
        df = moex_get_request(session, f"{BASE_ISS}/securities.json", "securities", params)
    df = df.reset_index(drop=True)
    # df = df.loc[df["group"].isin(["stock_bonds"])]
    return df#.drop_duplicates("secid").reset_index(drop=True)


def load_stocks_info() -> pd.DataFrame:
    """
    каталог торгуемых акций
    """
    with requests.Session() as session:
        params = {
            'engine': 'stock',
            'market': 'shares',
            "group_by": "group",
            "group_by_filter": "stock_shares",
            'is_trading': 1,
            'limit': 100,
            'iss.meta': 'off',
            'iss.only': 'securities'
        }
        df = moex_get_request(session, f"{BASE_ISS}/securities.json", "securities", params)
    return df.drop_duplicates("secid").reset_index(drop=True)


def find_similar_stocks(usr_ticker: str) -> list:
    """
    поиск компаний с обычными и привелигерованными акциями
    """
    tickers = load_stocks_info()['secid'].values.tolist()
    usr_ticker = usr_ticker.strip().upper()
    similar_stks = [i for i in tickers if i.startswith(usr_ticker)]
    return similar_stks




