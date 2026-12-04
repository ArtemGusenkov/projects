from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import START, END, StateGraph
from states import ModMessageState
import nodes

graph_builder = StateGraph(ModMessageState)
graph_builder.add_node('classifier', nodes.question_classifier_llm)
graph_builder.add_node('ticker_finder', nodes.ticker_finder)
graph_builder.add_node('stocks_human_help', nodes.human_stock_choose)
graph_builder.add_node('simple_stock_answer', nodes.simple_stock_answer)
graph_builder.add_node('bond_answer', nodes.simple_bonds_answ)
graph_builder.add_node('other', nodes.other_question_answ)
graph_builder.add_node('not_finance', nodes.not_finansial_answ)
graph_builder.add_node('news', nodes.news_answ)
graph_builder.add_node('commodities', nodes.commodities_answ)

graph_builder.add_edge(START, 'classifier')
graph_builder.add_conditional_edges(
    'classifier', 
    nodes.classifier_router, 
    {
        'ticker_finder':'ticker_finder',
        'bonds_smt':'bond_answer',
        'news':'news',
        'commodities':'commodities',
        'other':'other',
        'not_finance':'not_finance',
        'end':END
        }
    )
graph_builder.add_conditional_edges(
    'ticker_finder', 
    nodes.router_2_usr_help, 
    {
        'human_stock_choose':'stocks_human_help',
        'simple_stock_answer':'simple_stock_answer',
        }
    )
graph_builder.add_edge('stocks_human_help', 'simple_stock_answer')
graph_builder.add_edge('bond_answer', END)
graph_builder.add_edge('simple_stock_answer', END)
graph_builder.add_edge('other', END)
graph_builder.add_edge('not_finance', END)

memory = InMemorySaver()
graph = graph_builder.compile(checkpointer=memory)

