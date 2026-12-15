"""
HukukMind — Retrieval CLI'ı
============================
Vektör deposunu ingest.py'nin yazdığı haliyle sorgular. LLM çağırmaz;
retrieval kalitesini gözle kontrol etmek ve prompt'u görmek için kullanılır.

Kullanım:
    python query.py                              # etkileşimli mod
    python query.py -q "adil yargılanma hakkı"   # tek sorgu
    python query.py -s Anayasa -k 5              # kaynağa göre filtre
    python query.py -q "..." --show-prompt       # LLM'e verilecek promptu bas
    python query.py -q "..." --no-threshold      # skor eşiğini uygulama
"""

from __future__ import annotations

import argparse
from textwrap import dedent

from langchain_core.documents import Document

from config import settings
from logging_config import setup_logging
from retrieval import count_chunks, format_docs, get_vectorstore, search


class Colors:
    HEADER = "\033[95m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RESET = "\033[0m"


BAR_WIDTH = 20


def _relevance_bar(score: float) -> str:
    """
    Skoru görsel çubuğa çevirir.

    Skor [0,1] dışına çıkabildiği için (farklı mesafe fonksiyonlarında negatif
    bile olabiliyor) değer kırpılıyor; eskiden `"░" * (20 - bar)` negatif
    çarpanla bozuk çıktı üretiyordu.
    """
    clamped = min(max(score, 0.0), 1.0)
    filled = round(clamped * BAR_WIDTH)
    return "█" * filled + "░" * (BAR_WIDTH - filled)


def display_results(results: list[tuple[Document, float]], query: str) -> None:
    print(f"\n{Colors.BOLD}{'─' * 60}{Colors.RESET}")
    print(f"{Colors.BOLD}  Sorgu: {Colors.CYAN}{query}{Colors.RESET}")
    print(f"{Colors.BOLD}{'─' * 60}{Colors.RESET}")

    if not results:
        print(f"\n  {Colors.YELLOW}Eşiği geçen sonuç yok "
              f"(eşik: {settings.retrieval_score_threshold}).{Colors.RESET}\n")
        return

    for i, (doc, score) in enumerate(results, start=1):
        source = doc.metadata.get("source", "?")
        doc_type = doc.metadata.get("type", "?")
        badge = f"{Colors.BLUE}{source}{Colors.RESET}" if source == "Anayasa" else f"{Colors.YELLOW}{source}{Colors.RESET}"

        print(f"\n  {Colors.BOLD}[{i}]{Colors.RESET} {badge}  •  {Colors.DIM}{doc_type}{Colors.RESET}")
        print(f"      Benzerlik: [{_relevance_bar(score)}] {score:.4f}")

        extras = {k: v for k, v in doc.metadata.items() if k not in ("source", "type", "record_index")}
        if extras:
            print(f"      {Colors.DIM}Metadata: "
                  f"{', '.join(f'{k}={v}' for k, v in extras.items())}{Colors.RESET}")

        content = doc.page_content.strip()
        if len(content) > 500:
            content = content[:500] + "…"
        print(f"      {Colors.DIM}{'─' * 36}{Colors.RESET}")
        print(f"      {content}")

    print(f"\n{Colors.BOLD}{'─' * 60}{Colors.RESET}\n")


def build_rag_prompt(query: str, results: list[tuple[Document, float]]) -> str:
    """Retrieval sonucundan LLM'e verilecek promptu kurar."""
    context = format_docs([doc for doc, _ in results])
    return dedent(f"""\
    Sen bir Türk hukuku uzmanısın. Aşağıdaki bağlam bilgilerini kullanarak
    soruyu yanıtla. Yanıtını yalnızca verilen bağlama dayandır.
    Bağlamda yeterli bilgi yoksa bunu açıkça belirt.

    === BAĞLAM ===
    {context}

    === SORU ===
    {query}

    === YANIT ===
    """)


def interactive_mode(top_k: int, source_filter: str | None, threshold: float | None) -> None:
    print(f"{Colors.BOLD}{'=' * 60}{Colors.RESET}")
    print(f"{Colors.BOLD}  HukukMind — Etkileşimli Retrieval{Colors.RESET}")
    print(f"{Colors.BOLD}{'=' * 60}{Colors.RESET}")
    print(f"  Top-K  : {top_k}")
    print(f"  Filtre : {source_filter or 'tüm kaynaklar'}")
    print(f"  Eşik   : {settings.retrieval_score_threshold if threshold is None else threshold}")
    print(f"  {Colors.DIM}'quit' çıkış · 'filter <kaynak>' filtre · 'prompt' son promptu göster{Colors.RESET}\n")

    last_prompt: str | None = None

    while True:
        try:
            user_input = input(f"{Colors.GREEN}Soru > {Colors.RESET}").strip()
        except (EOFError, KeyboardInterrupt):
            print(f"\n{Colors.DIM}Görüşürüz.{Colors.RESET}")
            break

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q", "çık"):
            break

        if user_input.lower().startswith("filter"):
            parts = user_input.split(maxsplit=1)
            source_filter = parts[1] if len(parts) == 2 and parts[1].lower() != "none" else None
            print(f"  {Colors.CYAN}Filtre: {source_filter or 'tüm kaynaklar'}{Colors.RESET}\n")
            continue

        if user_input.lower() == "prompt":
            print(f"\n{Colors.DIM}{last_prompt or 'Henüz sorgu yapılmadı.'}{Colors.RESET}\n")
            continue

        results = search(user_input, k=top_k, source=source_filter, score_threshold=threshold)
        display_results(results, user_input)
        last_prompt = build_rag_prompt(user_input, results)


def main() -> None:
    parser = argparse.ArgumentParser(description="HukukMind — vektör deposu sorgulama aracı")
    parser.add_argument("--query", "-q", default=None, help="Tek sorgu (etkileşimli modu atlar)")
    parser.add_argument("--source", "-s", default=None, help="Kaynak filtresi (ör. Anayasa)")
    parser.add_argument("--top-k", "-k", type=int, default=settings.retriever_k)
    parser.add_argument("--show-prompt", action="store_true", help="LLM promptunu bas")
    parser.add_argument("--no-threshold", action="store_true", help="Skor eşiğini uygulama")
    args = parser.parse_args()

    setup_logging("WARNING")  # CLI çıktısı okunur kalsın

    threshold = 0.0 if args.no_threshold else None
    chunks = count_chunks(get_vectorstore())
    print(f"{Colors.GREEN}Vektör deposu yüklendi — {chunks:,} chunk "
          f"({settings.chroma_persist_dir}).{Colors.RESET}\n")
    if chunks == 0:
        print(f"{Colors.YELLOW}Depo boş. Önce `python ingest.py` çalıştırın.{Colors.RESET}")
        return

    if args.query:
        results = search(args.query, k=args.top_k, source=args.source, score_threshold=threshold)
        display_results(results, args.query)
        if args.show_prompt:
            print(build_rag_prompt(args.query, results))
    else:
        interactive_mode(args.top_k, args.source, threshold)


if __name__ == "__main__":
    main()
