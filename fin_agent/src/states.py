from typing import TypedDict, Literal
from pydantic import Field, BaseModel

class ModMessageState(TypedDict):
    question: str
    question_type: Literal['stocks_quotes','bonds_quotes','news','commodities','other','not_finance'] | None = None
    history: list[dict[str, str]]
    answer: str
    ticker: str
    types: str | list[str] | None = None

class ClassifierAnswer(TypedDict):
    question_type: Literal['stocks_quotes','bonds_quotes','news','commodities','other','not_finance']

class TickerFind(TypedDict):
    ticker: str
    type: Literal['common', 'pref'] | None = None

class StocksTypes(TypedDict):
    types: list[str]

class StocksAnswer(TypedDict):
    answer: str

    