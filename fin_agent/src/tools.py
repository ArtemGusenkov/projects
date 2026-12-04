import requests
import pandas as pd
from langchain.tools import tool
from datetime import date, timedelta
import truststore
import re
import yfinance as yf


truststore.inject_into_ssl()

BASE_ISS = 'https://iss.moex.com/iss'

@tool
def get_today_date() -> str:
    '''
    функция для получения даты текущего дня в формате YYYY-MM-DD
    '''
    today = date.today().isoformat()
    return str(today)


@tool
def get_custom_date(n_days:int) -> str:
    '''
    функция для получения даты отсчитывая несколько дней назад от текущей даты в формате YYYY-MM-DD
    входные данные:  
        - n_days: промежуток времени в днях который нужно отсчитать от заданой даты 
    выходные данные:
                str
    '''
    today = date.today()
    past_date = (today - timedelta(days=n_days)).isoformat()
    return str(past_date)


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

    # print(f'{ticker}, {interval}, {start_date}, {end_date}')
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
    '''
    функция для поиска облигаций одной компании\эмитента
    входные данные:  
        - company_name: навзавние компании
    выходные данные:
        - список названий облигаций компании
    '''
    company_name = company_name.lower()
    company_name = company_name.split(',')
    answ = []
    for i in company_name:
        df = load_bonds_info()
        names = df['emitent_title'].str.lower().fillna('').astype(str)
        bonds_list = df.loc[names.str.contains(i, regex=False)]
        bond_names = bonds_list['shortname'].values.tolist()
        answ.extend(bond_names)
    answ = ', '.join(answ)
    return answ

@tool
def commodity_price(commodity_ticker:str, start_date:str, end_date:str) -> str:
    '''
    функция для получения последней цены на природные ресурсы/товары
    (нефть, природный газ, золото, серебро, платина, палладий, медь, алюминий и т.п.)

    входные данные:
        commodity_ticker: тикер ресурса (например 'GC=F':'золото', 'SI=F':'серебро', 'PL=F':'платина', 'HG=F':'медь', 'PA=F':'палладий', 'CL=F':'нефть', 'NG=F':'газ', 'BZ=F':'нефть Brent' )
        start_date: дата начала отсчета в виде строки 'YYYY-MM-DD'
        end_date: дата окогчания отсчета в виде строки 'YYYY-MM-DD' (день нужно брать на 1 больше чем последний, т.е. если нужно захватить 2026-12-01 то надо вставить 2026-12-02)
    
    выходные данные:
        строка содержащая словарь из дня и последней цены ресурса
    '''

    df = yf.download(
        tickers=[commodity_ticker],
        interval="1d",
        start=start_date,
        end=end_date,
        progress=False
        )
    return str(df["Close"].to_dict())


@tool
def telgrm_parser(query:str) -> str:
    '''
    функция для получения последних постов  инвестиционных телеграм-каналов
    и фильтрации их по ключевым словам из вопроса пользователя

    входные данные:
        query: ключевые слова для поиска по постам (например 'акции растут', 'нефть', 'санкции', 'ключевая ставка')
    выходные данные:
        найденные посты, либо сообщение, что ничего не найдено
    '''
    chanels_list = ['rbc_news', 'markettwits', 'bcs_express', 'cbrstocks', 'selfinvestor']
    keywords = [w.strip().lower() for w in re.split(' ', query)]
    found = []
    for ch in chanels_list:
        resp = requests.get(f'https://t.me/s/{ch}', timeout=20).text
        posts = html_2_posts(resp)
        for post in posts:
            text_lower = post['text'].lower()
            if not keywords or any(k in text_lower for k in keywords):
                found.append((post['datetime'], ch, post['text']))
    if not found:
        return 'по запросу в каналах ничего не найдено'
    
    found.sort(key=lambda x: x[0], reverse=True)
    lines = [f'[{dt}] @{ch}:\n{txt}' for dt, ch, txt in found[:15]]
    return '\n\n'.join(lines) 


def moex_get_request(session, url: str, end_point: str, params: dict) -> pd.DataFrame:
    '''
    базовый запрос к iss московской биржи
    '''
    lst_dfs = []
    start = 0
    while True:
        response = session.get(url, params={**params, 'start': start}, timeout=30)
        response.raise_for_status()
        data = response.json()[end_point]
        df = pd.DataFrame(data['data'], columns=data['columns'])
        if df.empty:
            break
        lst_dfs.append(df)
        start += len(df)
    return pd.concat(lst_dfs, ignore_index=True) 


def request_stocks_info(ticker: str, interval:int, start_date: str, end_date:str) -> pd.DataFrame:
    '''
    свечные данные переданного тикера акций
    '''
    ticker = ticker.strip().upper()
    url = f'{BASE_ISS}/engines/stock/markets/shares/securities/{ticker}/candles.json'
    params = {
            'from': start_date,
            'till': end_date,
            'interval': interval
        }
    numeric_cols = ['open', 'close', 'high', 'low', 'value', 'volume']
    with requests.Session() as session:
        df = moex_get_request(session, url, 'candles', params)
    df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric)

    return df


def load_bonds_info() -> pd.DataFrame:
    '''html
    каталог торгуемых облигаций
    '''
    url = f'{BASE_ISS}/securities.json'
    with requests.Session() as session:
        params = {
            'group_by': 'group', 
            'group_by_filter': 'stock_bonds',
            'limit': 100, 
            'iss.meta': 'off', 
            'iss.only': 'securities',
            'is_trading': 1,
        }
        df = moex_get_request(session, url, 'securities', params)
    df = df.reset_index(drop=True)
    # df = df.loc[df['group'].isin(['stock_bonds'])]
    return df#.drop_duplicates('secid').reset_index(drop=True)


def load_stocks_info() -> pd.DataFrame:
    '''
    каталог торгуемых акций
    '''
    url = f'{BASE_ISS}/securities.json'
    with requests.Session() as session:
        params = {
            'engine': 'stock',
            'market': 'shares',
            'group_by': 'group',
            'group_by_filter': 'stock_shares',
            'is_trading': 1,
            'limit': 100,
            'iss.meta': 'off',
            'iss.only': 'securities'
        }
        df = moex_get_request(session, url, 'securities', params)
    return df.drop_duplicates('secid').reset_index(drop=True)


def find_similar_stocks(usr_ticker: str) -> list:
    '''
    поиск компаний с обычными и привелигерованными акциями
    '''
    tickers = load_stocks_info()['secid'].values.tolist()
    usr_ticker = usr_ticker.strip().upper()
    similar_stks = [i for i in tickers if i.startswith(usr_ticker)]
    return similar_stks



def html_2_posts(html: str) -> list:
    '''
    достает из html телеграм-канала тексты постов и их датй и время
    '''
    texts = re.findall(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', html, re.S)
    times = re.findall(r'<time[^>]*datetime="([^"]+)"', html)
    posts = []
    for txt, dt in zip(texts, times):
        txt = re.sub(r'<[^>]+>', '', txt)
        posts.append({'datetime': dt, 'text': txt})
    return posts