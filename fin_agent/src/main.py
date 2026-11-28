from graph import graph
from langgraph.types import Command
import sys

def main():
    config = {'configurable': {'thread_id': '1'}}
    
    if len(sys.argv) == 1:
        question = 'какая сегодня цена акций сбера?'
        # raise ValueError('не передано аргументов для работы')       
    else:
        question = ' '.join(sys.argv[1:])

    resp = graph.invoke({'question': question}, config=config)

    while resp.get("__interrupt__"):
        interpt_mesg = resp["__interrupt__"][0].value
        print(interpt_mesg["question"])
        if interpt_mesg.get("error"):
            print(interpt_mesg["error"])
        user_choose = input("Тикер: ")
        resp = graph.invoke(Command(resume=user_choose), config=config)

    answer = resp.get('answer') or '(пустой ответ)'
    print('\n=== Ответ ===\n' + answer)

if __name__ == '__main__':
    main()




'''

'какая сегодня цена акций сбера?'
'что лучше всего сегодня купить на завтрак?'


'''