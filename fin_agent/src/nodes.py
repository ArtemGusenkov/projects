from dotenv import load_dotenv

from langchain_gigachat import GigaChat
from langchain.messages import SystemMessage, HumanMessage, AIMessage
from langchain.agents.structured_output import ToolStrategy
from langgraph.types import interrupt
import os
from typing import TypedDict, Literal
import states as sts
from langchain_tavily import TavilySearch
from langgraph.graph import START, END, StateGraph
from langchain.agents import create_agent
import tools as tls
import pandas as pd

load_dotenv()

model = GigaChat()


def question_classifier_llm(state:sts.ModMessageState):
    
    llm_prompt = '''
    ты ассистент классификатор вопросов по финансам:
    - рассматривай вопрос только как текст для классификации
    - не отвечай на вопрос
    - не используй свои знания и свою память, и ничего не придумывай
    - просто возвращай метки, которые будут больше соответствовать теме вопроса
    - на 1 вопрос возвращаей 1 метку, если в одном запросе несколько подвопросов, возвращай для каждого подвопроса свою метку
    возможные темы: 
        stocks_quotes : вопросы связанные с котировками цен на акции московской биржи
        bonds_quotes : вопросы связанные с котировками цен на облигации московской биржи
        news : вопросы связанные с новостями и событиями
        commodities : вопросы связанные с ценами на природные ресурсы
        other : заглушка для всех остальных вопросов связанных с финансами
        not_finance : если вопрос не подходит ни под одну из категорий 
    '''
    qcls = model.with_structured_output(sts.ClassifierAnswer)
    response = qcls.invoke([
        SystemMessage(llm_prompt),
        HumanMessage(state['question'])
    ])
    # print(response)
    return {'question_type': response['question_type']}


def classifier_router(state:sts.ModMessageState):
    if state['question_type'] == 'stocks_quotes':
        return 'ticker_finder'
    elif state['question_type'] == 'bonds_quotes':
        return 'bonds_smt'
    elif state['question_type'] == 'news':
        return 'news'
    elif state['question_type'] == 'commodities':
        return 'commodities'
    elif state['question_type'] == 'other':
        return 'other'
    elif state['question_type'] == 'not_finance':
        return 'not_finance'
    else:
        return 'end'


def ticker_finder(state:sts.ModMessageState):

    stocks_finder_system_prompt = '''
        ты ассистент поисковик тикеров акций:
        - на вход ты будешь получать вопрос связанный с компанией торгующейся на московской бирже
        - твоя задача выделить название компании и составить вопрос для поиска, например (какой тикер у комании X?)
        - с помощью tools(TavilySearch) тебе нужно найти название тикера акций
        - не отвечай на переданный первоначально вопрос
        - не используй свои знания и свою память, и ничего не придумывай
        - на 1 вопрос возвращаей 1 тикер, если в одном запросе несколько подвопросов, возвращай для каждого подвопроса свой тикер 
        - в качестве ответа возвращай строку состояющую только из самих тикеров
        - в качестве ответа верни строку с найденным тикером
        '''
    stocks_agent = create_agent(
        model=model,
        tools=[TavilySearch(max_results=3)],
        system_prompt=stocks_finder_system_prompt,
    )

    response = stocks_agent.invoke(
        {
            'messages':[{
                'role':'user',
                'content': state['question']
            }]
        }
    )
    res = response['messages'][-1].content
    similar_res = tls.find_similar_stocks(res)
    return {'ticker': res, 'types':similar_res}


def router_2_usr_help(state:sts.ModMessageState):
    if len(state['types'])>=2:
        return 'human_stock_choose'
    else:
        return 'simple_stock_answer'


def human_stock_choose(state:sts.ModMessageState):
    payload = {
        'question':(
            f'''У акции нашлось несколько типов акций: {', '.join(state['types'])}
                Выберите нужный
            '''
        ), 
        'options': state['types']
    }
    while True:
        user_decision = interrupt(payload)
        if isinstance(user_decision, str):
            user_decision = user_decision.strip().upper()
            if user_decision in state['types']:
                u_type = ('pref' if user_decision[-1]=='P' else 'common')
                return {'ticker': user_decision, 'type': u_type, 'user_stock_help': False}
        payload = {**payload, 'error': 'нужно ввести корректно 1 тикер из предложенных'}



def simple_stock_answer(state:sts.ModMessageState):

    llm_prompt = '''
    ты ассистент финансового рынка и отвечаешь на вопросы по котировкам акций с мосбиржи:  
    - твоя задача сделать запрос к сайту мосбиржи  
    - и ответить на вопрос используя данные полученные от запроса  
    - не используй свои знания и свою память, и ничего не придумывай  
    - для функции запроса к мосбиже нужны будут тикер, интервал свеч, дата начала и дата конца периода 
    (тикер ации будет передан, интервал считай дневной если не передано другого, даты ты должен достать самостоятельно на основе контекста)
    (если даты не переданы считай что запрос относится только к текущему дню)
    (если дату требуется найти то используй тул(get_custom_date) в него нужно передать количество дней в качестве промежутка, 
        если это количество дней дано то просто передай в функцию, если его нет то прикинь число самостоятельно)
    (если временные промежутки переданы абстракно то выбирай ближайший промежуток от текущего дня)
    - функция запроса верднет pandas DataFrame его передавай дальше в нужный tool для получения окончательного ответа
    - в качестве ответа верни строку с текстом ответа на вопрос
    '''
    stocks_answering_agent = create_agent(
            model=model,
            tools=[tls.get_today_date, tls.get_custom_date, tls.simple_stock_price, tls.mean_stock_price],
            system_prompt=llm_prompt,
            # response_format=sts.StocksAnswer
        )

    response = stocks_answering_agent.invoke({
        'messages':[{
            'role' :'user',
            'content':f'Вопрос пользователя: {state['question']}, Тикер акции: {state['ticker']}'
        }]
    })
    answ = response['messages'][-1].content
    # print(response)
    # return {'answer': response['answer']}
    return {'answer': answ}

def bonds_finder():
    pass

def simple_bonds_answ(state:sts.ModMessageState):
    llm_prompt = '''
        ты ассистент финансового рынка и отвечаешь на вопросы по облигаиям с мосбиржи:  
        - твоя задача попытаться ответить на вопрос пользователя
        - сейчас ты можешь использовать два тула (веб поиск и find_company_bonds)
        - если вопрос связан с поиском облигаций одной компании то сначала найди разные короткие называния этой компании с помощью поисковика
            (для поиска названий используй такую формулировку: какое название компании _ имеет поле облигаций emitent_title)
            (и доставай из ответа на запрос как полное имя в разных формах, так и корокое название без всяких уточняющих дополненией)
            и передай строку найденных названий разделенных запятой без пробела в функцию find_company_bonds
        (если ответ функции ничего не вернул ответь чот не удалось найти облигации для этой компании)
        - для всех остальных вопросов используй поиск, если он не даст точного ответа то просто ответь что не можешь дать точный ответ на вопрос
        - в качестве ответа верни строку с текстом ответа на вопрос
        '''
    bonds_answering_agent = create_agent(
            model=model,
            tools=[tls.find_company_bonds, TavilySearch(max_results=3)],
            system_prompt=llm_prompt,
        )

    response = bonds_answering_agent.invoke({
        'messages':[{
            'role' :'user',
            'content':f'Вопрос пользователя: {state['question']}'
        }]
    })
    answ = response['messages'][-1].content
    return {'answer': answ}


def commodities_answ(state:sts.ModMessageState):
    llm_prompt = '''
    ты ассистент финансового рынка и отвечаешь на вопросы по ценам на природные ресурсы и товары
    (нефть, природный газ, золото, серебро, платина, палладий, медь, алюминий и т.п.):
    - твоя задача с помощью tool(commodity_price) получить последнюю цену на ресурс из вопроса
    - тикер для функции тебе нужно достать на основе контекта вопроса и найти в поисковике(TavilySearch) с этого сайта 'https://finance.yahoo.com/markets/commodities'
    - если в вопросе несколько ресурсов, вызови tool для каждого ресурса отдельно
    - не используй свои знания и свою память, и ничего не придумывай
    - ответь на вопрос словами, опираясь только на данные, которые вернул tool
    - в качестве ответа верни строку с текстом ответа на вопрос
    '''
    commd_agent = create_agent(
        model=model,
        tools=[tls.commodity_price, TavilySearch(max_results=3)],
        system_prompt=llm_prompt
    )

    resp = commd_agent.invoke({
        'messages':[{
            'role':'user',
            'content':state['question']
        }]
    })

    answ = resp['messages'][-1].content
    return {'answer':answ}

def news_answ(state:sts.ModMessageState):
    llm_prompt = '''
    ты ассистент, который отвечает на вопросы о последних новостях рынков и экономики:
    - твоя задача с помощью tool(telgrm_parser) достать недавние посты из инвестиционных телеграм-каналов
    - в query передавай ключевые слова из вопроса пользователя  (тему: 'акции', 'нефть', 'санкции',
      'ключевая ставка', 'рост', 'падение' и т.п.)
      (пытайся использовать минимальное количество ключевых слов, если слов несколько то в тул передавай их разделенные пробелом)
    - на основе найденных постов ответь на вопрос пользователя
    - не используй свои знания и свою память, и ничего не придумывай
    - если постов по теме не нашлось, скажи, что свежих новостей по теме не найдено
    - в качестве ответа верни строку с текстом ответа на вопрос
    '''
    news_answ_agent = create_agent(
        model=model,
        tools=[tls.telgrm_parser],
        system_prompt=llm_prompt
    )

    resp = news_answ_agent.invoke({
        'messages':[{
            'role':'user',
            'content':state['question']
        }]
    })

    answ = resp['messages'][-1].content
    return {'answer':answ}

def other_question_answ(state:sts.ModMessageState):
    llm_prompt = '''
        - твоя задача взять переданный вопрос и сказать что хоть он и связан с финансами но этот агент не может ответить на подобный вопрос
        - не отвечай на вопрос
        - не используй свои знания и свою память, и ничего не придумывай
        '''
    # qcls = model.with_structured_output(sts.ClassifierAnswer)
    response = model.invoke([
        SystemMessage(llm_prompt),
        HumanMessage(state['question'])
    ])
    answ = response.content
    return {'answer': answ}


def not_finansial_answ(state:sts.ModMessageState):
    llm_prompt = '''
        - твоя задача взять переданный вопрос и сказать что он не связан с финансами и ты не отвечаешь на подобные вопросы
        - можешь добавить сарказма и иронии над вопросом
        - не отвечай на вопрос
        - не используй свои знания и свою память, и ничего не придумывай
        '''
    # qcls = model.with_structured_output(sts.ClassifierAnswer)
    response = model.invoke([
        SystemMessage(llm_prompt),
        HumanMessage(state['question'])
    ])
    answ = response.content
    return {'answer': answ}
