import json

import pandas as pd
from dotenv import load_dotenv

from retrieval import question_rephraser, reranker, retriever_search
from vectors_bd import create_q_client, embedder

BD_NAME = "Sherlock_books"


def retrieval_metrics(answer_ids, retrieved_ids, k=5):
    if type(answer_ids) == int:
        answer_ids = [answer_ids]
    answer_ids = [int(i) for i in answer_ids]
    if retrieved_ids == []:
        return {
            "recall@k": None,
            "precision@k": None,
            "hit@k": None,
            "mean_reciprocal_rank": None,
        }
    k = min(k, len(retrieved_ids))
    retrieved_ids = retrieved_ids[:k]
    union_lists = [id for id in retrieved_ids if id in answer_ids]
    recall = len(union_lists) / len(answer_ids) if answer_ids else 0
    precision = len(union_lists) / k
    hit_rate = 1 if union_lists != [] else 0
    if union_lists != []:
        for rank, id in enumerate(retrieved_ids, 1):
            if id in answer_ids:
                mrr = 1 / rank
                break
    else:
        mrr = None
    return {
        f"recall@{k}": recall,
        f"precision@{k}": precision,
        f"hit@{k}": hit_rate,
        f"mean_reciprocal_rank@{k}": mrr,
    }


def eval_retriever(
    gold_set_path,
    bd_name,
    rewrite_question=False,
    rerank=False,
    retrieval_mode="hybrid",
    k1=5,
    k2=10,
    k3=20,
    additional_inf="",
):
    load_dotenv()

    q_client = create_q_client()
    emb = embedder()

    df = pd.DataFrame(
        columns=[
            f"recall@{k1}",
            f"recall@{k2}",
            f"recall@{k3}",
            f"precision@{k1}",
            f"precision@{k2}",
            f"precision@{k3}",
            f"hit@{k1}",
            f"hit@{k2}",
            f"hit@{k3}",
            f"mean_reciprocal_rank@{k1}",
            f"mean_reciprocal_rank@{k2}",
            f"mean_reciprocal_rank@{k3}",
        ]
    )

    gold_set = read_gold_dataset(gold_set_path)
    chunks = load_chunks_from_qdrant(q_client, bd_name)
    gold_chunks, chunks_metrics = match(gold_set, chunks)

    for i in gold_chunks:
        question = i["gold_question"]
        if rewrite_question:
            question = question_rephraser(question)
        answ_ids = i["gold_chunks"]
        top_k_points = retriever_search(
            q_client, bd_name, emb, question, k=max(k1, k2, k3), mode=retrieval_mode
        )
        if rerank:
            top_k_points = reranker(question, top_k_points)
        retrieved_ids = [point["chunk_id"] for point in top_k_points]
        metrics_k1 = retrieval_metrics(answ_ids, retrieved_ids, k=k1)
        metrics_k2 = retrieval_metrics(answ_ids, retrieved_ids, k=k2)
        metrics_k3 = retrieval_metrics(answ_ids, retrieved_ids, k=k3)
        df.loc[len(df), :] = {
            f"recall@{k1}": metrics_k1[f"recall@{k1}"],
            f"recall@{k2}": metrics_k2[f"recall@{k2}"],
            f"recall@{k3}": metrics_k3[f"recall@{k3}"],
            f"precision@{k1}": metrics_k1[f"precision@{k1}"],
            f"precision@{k2}": metrics_k2[f"precision@{k2}"],
            f"precision@{k3}": metrics_k3[f"precision@{k3}"],
            f"hit@{k1}": metrics_k1[f"hit@{k1}"],
            f"hit@{k2}": metrics_k2[f"hit@{k2}"],
            f"hit@{k3}": metrics_k3[f"hit@{k3}"],
            f"mean_reciprocal_rank@{k1}": metrics_k1[f"mean_reciprocal_rank@{k1}"],
            f"mean_reciprocal_rank@{k2}": metrics_k2[f"mean_reciprocal_rank@{k2}"],
            f"mean_reciprocal_rank@{k3}": metrics_k3[f"mean_reciprocal_rank@{k3}"],
        }
    mean_metrics = df.mean(axis=0)

    with open(r"../eval_result/eval_result.txt", "a") as f:
        f.writelines(f"{bd_name}\n")
        if len(additional_inf) > 0:
            f.writelines(f"{additional_inf}\n")
        for metric in mean_metrics.index:
            f.writelines(f"{metric}: {mean_metrics[metric] * 100:.2f} %\n")
        f.writelines("\n\n")


def load_chunks_from_qdrant(q_client, bd_name):
    chunks = []
    offset = None
    while True:
        points, next_offset = q_client.scroll(
            collection_name=bd_name,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        for p in points:
            payload = p.payload or {}
            chunks.append(
                {
                    "chunk_id": str(p.id),
                    "text": payload.get("text"),
                    "title": payload.get("title"),
                    "chapter": payload.get("chapter"),
                    "part": payload.get("part"),
                }
            )
        if next_offset is None:
            break
        offset = next_offset
    return chunks


def ngrams_generator(text: str, n=5):
    text = text.split(" ")
    ngrams = set()
    for i in range(len(text) - n + 1):
        ngrams.add(" ".join(text[i : i + n]))
    return ngrams


def fragment_matches(in_text: str, chunk_text: str):
    in_text_ngram = ngrams_generator(in_text)
    chunk_text_ngram = ngrams_generator(chunk_text)
    text_in_chunk = (
        len(in_text_ngram & chunk_text_ngram) / len(in_text_ngram)
        if in_text_ngram
        else 0
    )
    chunk_in_text = (
        len(chunk_text_ngram & in_text_ngram) / len(chunk_text_ngram)
        if chunk_text_ngram
        else 0
    )
    return text_in_chunk, chunk_in_text


def read_gold_dataset(path: str):
    with open(path, encoding="utf-8") as f:
        gold_ds = json.load(f)
    return gold_ds


def match(dataset, chunks, coverage=0.2):

    stats = dict(fragments=0, matched=0, zero=0)
    res = []
    for q in dataset:
        p_res = {"gold_question": q.get("question"), "gold_chunks": []}
        for fragment in q.get("gold_fragments", []):
            stats["fragments"] += 1
            df = pd.DataFrame(chunks)
            chunks_cans = df[df["title"] == fragment.get("title")].to_dict("records")
            gold_ids = []

            for i in chunks_cans:
                fwd, rev = fragment_matches(fragment["text"], i["text"])
                if fwd >= coverage or rev >= coverage:
                    gold_ids.append(int(i["chunk_id"]))
            p_res["gold_chunks"].extend(gold_ids)

            if gold_ids:
                stats["matched"] += 1
            else:
                stats["zero"] += 1
        res.append(p_res)
    return res, stats


if __name__ == "__main__":
    eval_retriever()
