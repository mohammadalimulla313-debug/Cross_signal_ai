"""Explicit CPU evaluation. Run in a fresh interpreter, outside pytest."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from backend.isolated_workspace import configure

ROOT = Path(__file__).resolve().parent
DATASETS = ("original", "corroboration", "semantic", "references", "existing", "independent")


@contextmanager
def offline():
    def deny(*args, **kwargs):
        raise RuntimeError("Network disabled for offline evaluation")

    original = socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo
    try:
        socket.socket.connect = socket.socket.connect_ex = socket.getaddrinfo = deny
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = original


def probe(provider):
    from backend.app.services import entity_extractor as ner
    from backend.app.services.semantic_similarity import SEMANTIC_ENGINE as model
    start = perf_counter()
    nlp = ner._get_spacy_nlp()
    assert nlp is not None and "ner" in nlp.pipe_names
    ner_load = perf_counter()-start
    hits = ner.extract_entities_from_text("Alice Brown visited London on Wednesday.")
    assert any(e["extraction_method"] == "spacy_ner" for e in hits)
    texts = ["Please pay the insurance fee.", "कृपया बीमा शुल्क जमा करें।",
             "Beema ki fees jama karo.", "The library is closed for repairs."]
    assert any("\u0900" <= c <= "\u097f" for c in texts[1])
    scores, version = model.compute_similarity_matrix(texts)
    assert model.provider == provider and model.fallback_reason is None, model.fallback_reason
    meta = dict(provider=provider, version=version, load_seconds=model.load_seconds,
                spacy=nlp.meta["version"], ner_load_seconds=ner_load,
                ner_types=sorted({e["entity_type"] for e in hits}),
                english_hindi=float(scores[0,1]), english_hinglish=float(scores[0,2]),
                english_control=float(scores[0,3]))
    if provider != "tfidf":
        import torch
        from sentence_transformers import SentenceTransformer
        instance = model._st_model
        assert isinstance(instance, SentenceTransformer) and instance.device.type == "cpu"
        assert all(v.shape == (384,) for v in model._embedding_cache.values())
        assert model.encoded_count == 4 and scores[0,1] > scores[0,3]
        model.compute_similarity_matrix(texts)
        assert model.encoded_count == 4 and instance is model._st_model
        meta.update(dimension=384, torch=str(torch.__version__), device=str(instance.device),
                    cache_reuse=True)
    print(meta, flush=True)
    return meta


def evaluate(provider, root, output):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.app.database import Base
    from backend.app.services.semantic_similarity import SEMANTIC_ENGINE
    from .run_batch import operational_rows
    from backend.tests.evaluation_3b3.run_evaluation import predict
    from backend.tests.evaluation_3b3.validate_dataset import validate as validate_old
    from .validate import validate
    assert validate_old() == json.loads((ROOT.parent/"evaluation_3b3"/"manifest.json").read_text())
    validate()
    meta = probe(provider)
    output.mkdir(parents=True, exist_ok=True)
    (output/"provider.json").write_text(json.dumps(meta, indent=2))
    for name in DATASETS:
        db = create_engine(f"sqlite:///{(root/(name+'.sqlite')).as_posix()}")
        try:
            Base.metadata.create_all(db)
            sessions = sessionmaker(bind=db, autoflush=False, expire_on_commit=False)
            before = SEMANTIC_ENGINE.encoded_count
            predict((None, sessions), operational_rows(name), output/name,
                    infer_groups=True, real_provider=provider)
            if provider != "tfidf":
                assert SEMANTIC_ENGINE.encoded_count > before
        finally:
            db.dispose()
    sys.path.insert(0, str(ROOT))
    from .summarize import summarize
    summarize(output)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("provider", choices=["tfidf", "sentence_transformer", "hybrid"])
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as directory, offline():
        configure(Path(directory), args.provider)
        if args.probe:
            probe(args.provider)
        else:
            evaluate(args.provider, Path(directory), ROOT/"results_batch4"/args.provider)
