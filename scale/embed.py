"""Embed ABO item texts with a multilingual sentence-embedding model (CPU).

    python scale/embed.py --model intfloat/multilingual-e5-small            # full corpus
    python scale/embed.py --model BAAI/bge-m3 --bench 512                    # throughput probe only

Writes .cache/scale/emb_<model-slug>.npy (float32, L2-normalised, row i == abo_items.jsonl idx i)
and scale/results/embed_<slug>.json with timing (items/sec). Benchmark mode writes only the json.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "scale"
RESULTS = Path(__file__).resolve().parent / "results"

# Models that expect an instruction prefix on passages / queries.
PREFIX = {
    "intfloat/multilingual-e5-small": ("passage: ", "query: "),
    "intfloat/multilingual-e5-base": ("passage: ", "query: "),
}


def slug(model: str) -> str:
    return model.split("/")[-1]


class OrtEncoder:
    """onnxruntime fp32 encoder using the repo's own onnx/model.onnx export, mean pooling + L2 norm
    (the pooling e5 and the paraphrase-multilingual models use). Length-sorted batches."""

    def __init__(self, model: str, max_seq: int, threads: int):
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        tok_path = hf_hub_download(model, "tokenizer.json")
        self.tok = Tokenizer.from_file(tok_path)
        self.tok.enable_truncation(max_seq)
        self.tok.enable_padding()
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.sess = ort.InferenceSession(hf_hub_download(model, "onnx/model.onnx"), so,
                                         providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.sess.get_inputs()}
        self.threads = threads

    def encode(self, texts: list[str], batch_size: int = 128, **_) -> np.ndarray:
        order = np.argsort([len(t) for t in texts])
        out = np.empty((len(texts), 0), dtype=np.float32)
        res: list[np.ndarray] = []
        for s in range(0, len(texts), batch_size):
            idx = order[s:s + batch_size]
            enc = self.tok.encode_batch([texts[i] for i in idx])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self.inputs:
                feed["token_type_ids"] = np.zeros_like(ids)
            h = self.sess.run(None, feed)[0]
            m = mask[..., None].astype(np.float32)
            v = (h * m).sum(1) / np.maximum(m.sum(1), 1e-9)
            res.append(v / np.linalg.norm(v, axis=1, keepdims=True))
        dim = res[0].shape[1]
        out = np.empty((len(texts), dim), dtype=np.float32)
        out[order] = np.concatenate(res)
        return out


def _threads(m) -> int:
    if isinstance(m, OrtEncoder):
        return m.threads
    import torch
    return torch.get_num_threads()


def load_model(model: str, max_seq: int, backend: str = "torch"):
    if backend == "ort":
        return OrtEncoder(model, max_seq, int(os.environ.get("EMBED_THREADS", max(1, (os.cpu_count() or 2) // 2))))
    import torch
    from sentence_transformers import SentenceTransformer

    torch.set_num_threads(int(os.environ.get("EMBED_THREADS", max(1, (os.cpu_count() or 2) // 2))))
    m = SentenceTransformer(model, device="cpu")
    m.max_seq_length = max_seq
    return m


def encode(m, texts: list[str], batch: int) -> np.ndarray:
    if isinstance(m, OrtEncoder):
        return m.encode(texts, batch_size=batch)
    return m.encode(texts, batch_size=batch, normalize_embeddings=True,
                    convert_to_numpy=True, show_progress_bar=False).astype(np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="intfloat/multilingual-e5-small")
    ap.add_argument("--max-seq", type=int, default=64)
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--bench", type=int, default=0, help="only time N random items, save nothing big")
    ap.add_argument("--chunk", type=int, default=8192)
    ap.add_argument("--backend", choices=["torch", "ort"], default="torch",
                    help="torch = sentence-transformers; ort = onnxruntime on the repo's onnx/model.onnx")
    ap.add_argument("--queries-only", action="store_true", help="only embed data/queries.jsonl")
    args = ap.parse_args()

    rows = [json.loads(l) for l in (CACHE / "abo_items.jsonl").open(encoding="utf-8")]
    pre = PREFIX.get(args.model, ("", ""))[0]
    texts = [pre + r["text"] for r in rows]
    m = load_model(args.model, args.max_seq, args.backend)
    s = slug(args.model)
    RESULTS.mkdir(parents=True, exist_ok=True)

    if args.bench:
        rng = np.random.default_rng(0)
        sel = rng.choice(len(texts), size=args.bench, replace=False)
        sample = [texts[i] for i in sel]
        encode(m, sample[:64], args.batch)  # warm-up
        t0 = time.perf_counter()
        e = encode(m, sample, args.batch)
        dt = time.perf_counter() - t0
        info = {"model": args.model, "mode": "bench", "n": args.bench, "dim": int(e.shape[1]),
                "max_seq": args.max_seq, "seconds": round(dt, 2), "items_per_sec": round(args.bench / dt, 1),
                "projected_full_corpus_minutes": round(len(texts) / (args.bench / dt) / 60, 1),
                "cpu": platform.processor(), "backend": args.backend, "threads": _threads(m),
                "batch": args.batch}
        print(json.dumps(info, indent=2))
        (RESULTS / f"embed_bench_{s}_{args.backend}.json").write_text(json.dumps(info, indent=2))
        return

    # Shopping queries (data/queries.jsonl: EN / zh / yue / code-mixed) -> text->item query set.
    qrows = [json.loads(l) for l in (ROOT / "data" / "queries.jsonl").open(encoding="utf-8") if l.strip()]
    qpre = PREFIX.get(args.model, ("", ""))[1]
    np.save(CACHE / f"queries_{s}.npy", encode(m, [qpre + r["text"] for r in qrows], args.batch))
    print(f"embedded {len(qrows)} shopping queries")
    if args.queries_only:
        return

    out = CACHE / f"emb_{s}.npy"
    parts: list[np.ndarray] = []
    t0 = time.perf_counter()
    for i in range(0, len(texts), args.chunk):
        parts.append(encode(m, texts[i:i + args.chunk], args.batch))
        done = i + len(parts[-1])
        el = time.perf_counter() - t0
        print(f"{done}/{len(texts)}  {done / el:.0f} items/s  eta {(len(texts) - done) / (done / el) / 60:.1f} min", flush=True)
    dt = time.perf_counter() - t0
    emb = np.concatenate(parts)
    np.save(out, emb)
    info = {"model": args.model, "mode": "full", "n": len(texts), "dim": int(emb.shape[1]),
            "max_seq": args.max_seq, "seconds": round(dt, 1), "items_per_sec": round(len(texts) / dt, 1),
            "cpu": platform.processor(), "backend": args.backend, "threads": _threads(m),
            "batch": args.batch, "file": str(out.relative_to(ROOT))}
    print(json.dumps(info, indent=2))
    (RESULTS / f"embed_{s}.json").write_text(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
