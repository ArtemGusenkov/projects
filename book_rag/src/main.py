import sys

from dotenv import load_dotenv

import retrieval as ret
from answer_forming import answ_print, answer_question
from vectors_bd import create_q_client, embedder

BD_NAME = "Sherlock_books"

load_dotenv()


def rag_pipeline(
    q_client,
    bd_name,
    emb,
    question,
    mode="embeddings",
    rewrite_question=False,
    rerank=False,
):
    if rewrite_question:
        question = ret.question_rephraser(question)
    top_points = ret.retriever_search(q_client, bd_name, emb, question, mode)
    if rerank:
        top_points = ret.reranker(question, top_points)
    responcse = answer_question(question, top_points)
    answ_print(responcse)


def main():
    q_client = create_q_client()
    emb = embedder()
    args_in = sys.argv
    if len(args_in) == 2:
        question = args_in[1]
        rag_pipeline(q_client, BD_NAME, emb, question)

    elif len(args_in) == 3:
        mode = args_in[1]
        question = args_in[2]
        rag_pipeline(q_client, BD_NAME, emb, question, mode)
    else:
        raise ValueError("неправильные входные данные")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ошибка: ({type(exc).__name__}): {exc}")
