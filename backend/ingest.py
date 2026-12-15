"""
HukukMind — Vektör Veritabanı Ingest Pipeline (birleşik)
=========================================================
Eski `ingest.py` + `legal_qa_ingest.py` ikilisinin yerini alır. İkisi de
diskte olmayan dosya adlarını (`anayasa.jsonl`, `hukuk_verisi.jsonl`,
`turkish_constitution.jsonl`) beklediği için çalışmıyordu ve %95 aynı koddu.

Veri setleri aşağıdaki DATASETS kaydında tanımlıdır; yeni bir korpus eklemek
için tek yapılması gereken bu sözlüğe bir satır eklemek.

Kullanım:
    python ingest.py --list                 # tanımlı veri setleri
    python ingest.py --dry-run              # yazmadan chunk sayısını göster
    python ingest.py                        # Chroma + varsa dört karar dosyası
    python ingest.py --cases-only           # Chroma'ya dokunmadan karar indeksini kur
    python ingest.py --dataset anayasa      # yalnızca tek veri seti
    python ingest.py --no-reset             # mevcut koleksiyonun üstüne ekle

Karar indeksi yalnızca eğitim dosyalarındaki tekil premise metinlerini kullanır.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from case_index import CASE_FILES, build_index
from config import BASE_DIR, settings
from logging_config import setup_logging
from retrieval import count_chunks, get_embeddings, get_vectorstore, reset_cache

logger = logging.getLogger("ingest")

CHUNK_SIZE = 1200
CHUNK_OVERLAP = 150

ANAYASA_URL = "https://www.mevzuat.gov.tr/mevzuat?MevzuatNo=2709&MevzuatTur=1&MevzuatTertip=5"


# ──────────────────────────────────────────────────────────────────────────
# JSONL okuma
# ──────────────────────────────────────────────────────────────────────────
def read_jsonl(path: Path) -> list[dict]:
    """JSONL dosyasını okur; bozuk satırları atlar ve raporlar."""
    records: list[dict] = []
    skipped = 0
    with open(path, "r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                skipped += 1
                logger.warning("Bozuk JSON atlandı %s:%d → %s", path.name, line_number, exc)
                continue
            if isinstance(record, dict):
                records.append(record)
            else:
                skipped += 1
                logger.warning("Sözlük olmayan kayıt atlandı %s:%d", path.name, line_number)
    if skipped:
        logger.warning("%s: %d satır atlandı", path.name, skipped)
    return records


# ──────────────────────────────────────────────────────────────────────────
# Anayasa — madde bazlı doküman üretimi
# ──────────────────────────────────────────────────────────────────────────
# Bir maddenin metninin SONUNDA, bir sonraki maddenin başlığı yer alıyor
# (PDF'ten çıkarma artefaktı). Örn. Madde 1'in sonundaki
# "II. Cumhuriyetin nitelikleri" aslında Madde 2'nin başlığıdır.
# Bunu ayıklayıp doğru maddeye başlık olarak veriyoruz; ayrıca KISIM/BÖLÜM
# geçişlerini takip ederek her maddeye bölüm bilgisi ekliyoruz.
_HEADING_RE = re.compile(
    r"(?:(?P<bolum>(?:BİRİNCİ|İKİNCİ|ÜÇÜNCÜ|DÖRDÜNCÜ|BEŞİNCİ|ALTINCI|YEDİNCİ|SEKİZİNCİ"
    r"|DOKUZUNCU|ONUNCU)\s+(?:KISIM|BÖLÜM)(?:\s+[^.]{0,80}?)?)\s+)?"
    r"(?P<roman>[IVXLC]{1,7})\.\s+(?P<baslik>[^.]{3,120})\s*$"
)

_MADDE_NO_RE = re.compile(r"(\d+)")


def _clean_title(raw: str) -> str:
    """Başlık sonundaki dipnot numarasını ve fazla boşlukları temizler."""
    return re.sub(r"\s*\d{1,3}\s*$", "", raw).strip(" ,;–-")


def build_anayasa_documents(records: list[dict], dataset: "Dataset") -> list[Document]:
    """
    Anayasa kayıtlarını (şema: {madde_no, icerik}) Document'lere çevirir.

    Her madde tek bir Document olur (kör 1000 karakterlik bölme yerine
    madde sınırında bölme). Uzun maddeler ingest sonunda chunk'lanır.
    """
    documents: list[Document] = []
    pending_title: Optional[str] = None  # bir önceki kayıttan devreden başlık
    current_bolum: Optional[str] = None
    previous_number = 0
    in_ek_hukumler = False  # ana metin bitti, ek/geçici hükümler başladı

    for idx, record in enumerate(records):
        madde_no_raw = str(record.get("madde_no", "")).strip()
        content = str(record.get("icerik", "")).strip()
        if not content:
            continue

        # 1. Bu kaydın sonundaki başlığı ayıkla → bir SONRAKİ maddeye ait.
        next_title: Optional[str] = None
        match = _HEADING_RE.search(content)
        if match:
            next_title = _clean_title(match.group("baslik"))
            if match.group("bolum"):
                current_bolum = re.sub(r"\s+", " ", match.group("bolum")).strip()
            # Başlığı içerikten çıkar — bu maddenin metnine ait değil.
            content = content[: match.start()].strip()

        # 2. Madde numarası ve bölüm konumu
        number_match = _MADDE_NO_RE.search(madde_no_raw)
        number = int(number_match.group(1)) if number_match else None
        if number is not None:
            if number < previous_number:
                # Numara geriye sardı → ek/geçici hükümler bölümü başladı
                in_ek_hukumler = True
            previous_number = number

        metadata = {
            "source": dataset.source,
            "type": dataset.doc_type,
            "record_index": idx,
            "kanun_no": "2709",
            "kanun_adi": "T.C. Anayasası",
            "madde_no": madde_no_raw or "—",
            "source_url": ANAYASA_URL,
            "yururluk": "1982 Anayasası (güncel metin)",
        }
        if pending_title:
            metadata["madde_baslik"] = pending_title
        if current_bolum:
            metadata["bolum"] = current_bolum
        if in_ek_hukumler:
            metadata["kisim"] = "Ek ve Geçici Hükümler / Değişiklik Kanunları"

        documents.append(Document(page_content=content, metadata=metadata))
        pending_title = next_title

    return documents


# ──────────────────────────────────────────────────────────────────────────
# Yargı kararları (NLI örnek seti)
# ──────────────────────────────────────────────────────────────────────────
def build_generic_documents(records: list[dict], dataset: "Dataset") -> list[Document]:
    """
    {text, ...} şemalı kayıtları Document'lere çevirir.
    Metin alanı yoksa kayıt atlanır (eskiden tüm string alanlar birleştirilip
    metadata'ya da kopyalanıyordu → içerik duplikasyonu).
    """
    documents: list[Document] = []
    for idx, record in enumerate(records):
        content = str(record.get(dataset.text_field, "")).strip()
        if not content:
            logger.warning(
                "%s kaydı #%d '%s' alanı içermiyor, atlandı",
                dataset.name, idx, dataset.text_field,
            )
            continue

        metadata = {
            "source": dataset.source,
            "type": dataset.doc_type,
            "record_index": idx,
        }
        for key, value in record.items():
            if key != dataset.text_field and isinstance(value, (str, int, float, bool)):
                metadata[key] = value

        documents.append(Document(page_content=content, metadata=metadata))
    return documents


# ──────────────────────────────────────────────────────────────────────────
# Veri seti kaydı
# ──────────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Dataset:
    name: str
    filename: str
    source: str
    doc_type: str
    text_field: str = "text"
    builder: Callable[[list[dict], "Dataset"], list[Document]] = build_generic_documents
    description: str = ""

    @property
    def path(self) -> Path:
        return BASE_DIR / self.filename


DATASETS: dict[str, Dataset] = {
    "anayasa": Dataset(
        name="anayasa",
        filename="anayasa_final.jsonl",
        source="Anayasa",
        doc_type="Mevzuat",
        text_field="icerik",
        builder=build_anayasa_documents,
        description="1982 T.C. Anayasası, madde bazlı (206 kayıt)",
    ),
    "ictihat": Dataset(
        name="ictihat",
        filename="turkish_nli.jsonl",
        source="Yargı Kararları",
        doc_type="İçtihat",
        text_field="text",
        builder=build_generic_documents,
        description="Yargıtay/Danıştay karar özetleri (küçük örnek set)",
    ),
}


# ──────────────────────────────────────────────────────────────────────────
# Pipeline
# ──────────────────────────────────────────────────────────────────────────
def load_documents(names: Iterable[str]) -> list[Document]:
    """Seçili veri setlerini okuyup Document listesine çevirir."""
    documents: list[Document] = []
    for name in names:
        dataset = DATASETS[name]
        if not dataset.path.exists():
            raise FileNotFoundError(
                f"Veri dosyası bulunamadı: {dataset.path}\n"
                f"'{dataset.name}' veri seti için beklenen dosya: {dataset.filename}"
            )
        records = read_jsonl(dataset.path)
        built = dataset.builder(records, dataset)
        logger.info("%-10s %s → %d kayıt, %d doküman", dataset.name, dataset.filename, len(records), len(built))
        documents.extend(built)
    return documents


def chunk_documents(documents: list[Document]) -> list[Document]:
    """Yalnızca chunk sınırını aşan dokümanları böler; metadata korunur."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_documents(documents)
    for i, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = i
    return chunks


def ingest(names: list[str], dry_run: bool = False, reset: bool = True) -> int:
    """Veri setlerini vektör deposuna yazar. Yazılan chunk sayısını döndürür."""
    documents = load_documents(names)
    if not documents:
        logger.error("Hiç doküman üretilemedi — veri dosyalarını kontrol edin.")
        return 0

    chunks = chunk_documents(documents)
    logger.info("Toplam %d doküman → %d chunk", len(documents), len(chunks))

    if dry_run:
        logger.info("--dry-run: vektör deposuna yazılmadı.")
        _preview(chunks)
        return len(chunks)

    get_embeddings()  # modeli önden yükle (log sırası daha okunur olsun)
    vectorstore = get_vectorstore(create=True)

    if reset:
        logger.info("Mevcut '%s' koleksiyonu sıfırlanıyor...", settings.collection_name)
        vectorstore.reset_collection()

    # Büyük korpuslarda tek seferde göndermek bellek/timeout sorunu yaratabilir.
    batch_size = 256
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        vectorstore.add_documents(batch)
        logger.info("  %d/%d chunk yazıldı", min(start + batch_size, len(chunks)), len(chunks))

    total = count_chunks(vectorstore)
    logger.info("Tamamlandı — koleksiyonda %d chunk var (%s)", total, settings.chroma_persist_dir)
    _sanity_check()
    return total


def _preview(chunks: list[Document], limit: int = 3) -> None:
    for chunk in chunks[:limit]:
        meta = {k: v for k, v in chunk.metadata.items() if k != "chunk_index"}
        logger.info("  ör. %s", meta)
        logger.info("      %s…", chunk.page_content[:140].replace("\n", " "))


def _sanity_check() -> None:
    """İngest sonrası hızlı doğrulama sorguları."""
    from retrieval import search  # döngüsel import olmaması için burada

    for query in ("Anayasaya göre Türkiye Devletinin nitelikleri nelerdir?", "kişilik haklarına saldırı tazminat"):
        results = search(query, k=2, score_threshold=0.0)
        logger.info("Kontrol sorgusu: %r → %d sonuç", query, len(results))
        for doc, score in results:
            logger.info(
                "   [%.3f] %s %s | %s…",
                score,
                doc.metadata.get("source"),
                doc.metadata.get("madde_no", ""),
                doc.page_content[:90].replace("\n", " "),
            )


def main() -> int:
    parser = argparse.ArgumentParser(description="HukukMind vektör veritabanı ingest aracı")
    parser.add_argument(
        "--dataset", action="append", choices=sorted(DATASETS), metavar="AD",
        help="İngest edilecek veri seti (birden fazla kez verilebilir). Varsayılan: tümü.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Yazmadan yalnızca say ve önizle")
    parser.add_argument("--no-reset", action="store_true", help="Koleksiyonu sıfırlamadan üzerine ekle")
    parser.add_argument("--list", action="store_true", help="Tanımlı veri setlerini listele")
    parser.add_argument("--cases-only", action="store_true", help="Sadece karar indeksini yenile")
    args = parser.parse_args()
    if args.cases_only and (args.dataset or args.no_reset):
        parser.error("--cases-only, --dataset veya --no-reset ile birlikte kullanılamaz")

    setup_logging(settings.log_level, settings.log_json)

    if args.list:
        for dataset in DATASETS.values():
            status = "✓" if dataset.path.exists() else "✗ eksik"
            print(f"  {dataset.name:<10} {dataset.filename:<24} [{status}]  {dataset.description}")
        for path in CASE_FILES:
            print(f"  kararlar   {path.name:<24} [{'mevcut' if path.is_file() else 'eksik'}]")
        return 0

    names = args.dataset or sorted(DATASETS)
    try:
        if args.cases_only or (not args.dataset and settings.case_index_enabled and
                               any(path.exists() for path in CASE_FILES)):
            docs, parts = build_index(dry_run=args.dry_run)
            logger.info("Karar indeksi: %d tekil metin, %d parça", docs, parts)
            if args.cases_only:
                return 0
        count = ingest(names, dry_run=args.dry_run, reset=not args.no_reset)
    except (OSError, ValueError) as exc:
        logger.error("%s", exc)
        return 1
    return 0 if count else 1


if __name__ == "__main__":
    sys.exit(main())
