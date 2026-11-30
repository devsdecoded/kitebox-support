"""Rerank retrieved chunks with a cross-encoder.

A cross-encoder reads the question and one chunk TOGETHER and scores how well the chunk answers it.
That is more accurate than comparing two separately made embeddings, but it cannot be precomputed:
every question-chunk pair is a fresh model run. So we rerank only a short list (say the top 30 from
search), never the whole help center.
"""

from __future__ import annotations

import os
import time

from fastembed.rerank.cross_encoder import TextCrossEncoder

MODEL_DIR = os.getenv("KITEBOX_MODEL_DIR", os.path.expanduser("~/kitebox-models/fastembed"))


DEVICES = {"auto": ("CUDAExecutionProvider", "CPUExecutionProvider"),
           "gpu": ("CUDAExecutionProvider", "CPUExecutionProvider"),
           "cpu": ("CPUExecutionProvider",)}


class Reranker:
    """`device="auto"` uses the GPU when onnxruntime-gpu is installed and falls back to the CPU by itself
    (the viewer's CPU-only install). `"gpu"` and `"cpu"` are for timed experiments: they never fall back,
    so a number labelled GPU really came from the GPU."""

    def __init__(self, model: str = "Xenova/ms-marco-MiniLM-L-6-v2", device: str = "auto"):
        self.model = model
        self.device = device
        import onnxruntime as ort

        if hasattr(ort, "preload_dlls"):
            ort.preload_dlls()
        available = ort.get_available_providers()
        if device == "gpu" and "CUDAExecutionProvider" not in available:
            raise RuntimeError(f"device='gpu' needs onnxruntime-gpu with CUDA; available providers: {available}")
        providers = [p for p in DEVICES[device] if p in available]
        self._encoder = TextCrossEncoder(model, cache_dir=MODEL_DIR, providers=providers)

    def scores(self, question: str, texts: list[str]) -> list[float]:
        return [float(s) for s in self._encoder.rerank(question, texts)]

    def rerank(self, question: str, texts: list[str]) -> tuple[list[int], float]:
        """Indices of `texts` from best to worst, and the seconds the reranking took."""
        started = time.perf_counter()
        scores = self.scores(question, texts)
        order = sorted(range(len(texts)), key=lambda i: -scores[i])
        return order, time.perf_counter() - started
