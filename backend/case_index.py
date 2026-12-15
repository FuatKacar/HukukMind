"""Dört eğitim dosyasındaki tekil kaynak metinleri için yerel tam metin indeksi."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Iterator

from config import BASE_DIR, settings

logger = logging.getLogger(__name__)
CASE_FILES = tuple(BASE_DIR / f"hukuk_veriseti{i}.jsonl" for i in range(4))
CASE_SOURCE = "Yargı Kararları"
_FOLD = str.maketrans("ıöüçşğâîû", "ioucsgaiu")
_WORD = re.compile("[a-z0-9]+")
_SENSITIVE = re.compile(
    r"[\w.+-]+@[\w.-]+\.\w+|\bTR(?:\s*\d){24}\b|"
    r"(?<!\d)(?:\+?90[\s-]?)?0?\(?[2-5]\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)|"
    r"\d{10,}", re.I
)


def fold(text: str) -> str:
    return text.replace("İ", "i").lower().translate(_FOLD)


def passages(text: str) -> Iterator[str]:
    """Kısa, örtüşen parçalar oluştur. Model her metnin yalnızca ilk 128 tokenını okur."""
    start = 0
    while len(text) - start > 550:
        end = text.rfind(" ", start + 400, start + 550)
        if end < 0:
            end = start + 550
        yield text[start:end].strip()
        boundary = text.find(" ", end - 100, end)
        start = boundary + 1 if boundary >= 0 else end - 90
    yield text[start:].strip()


def read_cases(paths: tuple[Path, ...]) -> Iterator[tuple[str, str]]:
    seen: set[str] = set()
    for path in paths:
        rows = 0
        with path.open("rb") as stream:
            for rows, line in enumerate(stream, 1):
                # hypothesis, çelişki içerebilir. Kaynaklara ve metadata'ya taşınmaz.
                record = json.loads(line)
                text = record.get("premise")
                if not isinstance(text, str) or not text.strip():
                    raise ValueError(f"{path.name}:{rows} premise eksik")
                text = text.strip()
                key = hashlib.sha256(text.encode()).hexdigest()
                if key in seen:
                    continue
                seen.add(key)
                cleaned = _SENSITIVE.sub("[gizlendi]", text)
                yield key[:16], " ".join(cleaned.split())
        if not rows:
            raise ValueError(f"{path.name} boş")
        logger.info("%s: %d satır, toplam %d tekil metin", path.name, rows, len(seen))


def build_index(paths: tuple[Path, ...] = CASE_FILES, target: Path | None = None,
                dry_run: bool = False) -> tuple[int, int]:
    """Hatalı veya yarım yüklemede önceki indeksin üzerine yazma."""
    target = target or settings.case_index_path
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(f"Karar verisi bulunamadı: {path}")
    documents = chunks = 0
    if dry_run:
        for _, text in read_cases(paths):
            documents += 1
            chunks += sum(1 for _ in passages(text))
        return documents, chunks

    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=target.name + ".", delete=False) as tmp:
        staging = Path(tmp.name)
    try:
        with closing(sqlite3.connect(staging)) as db, db:
            db.execute("CREATE VIRTUAL TABLE cases USING fts5(terms, body UNINDEXED, ref UNINDEXED)")
            db.execute("CREATE TABLE stats (documents INTEGER, chunks INTEGER)")
            for ref, text in read_cases(paths):
                batch = [(fold(part), part, ref) for part in passages(text)]
                db.executemany("INSERT INTO cases VALUES (?, ?, ?)", batch)
                documents += 1
                chunks += len(batch)
            if not chunks or db.execute("SELECT count(*) FROM cases").fetchone()[0] != chunks:
                raise ValueError("Karar indeksi eksik")
            db.execute("INSERT INTO stats VALUES (?, ?)", (documents, chunks))
            db.execute("INSERT INTO cases(cases) VALUES ('integrity-check')")
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)
    return documents, chunks


def _open(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)


def case_counts() -> tuple[int, int]:
    path = settings.case_index_path
    if not settings.case_index_enabled or not path.is_file():
        return 0, 0
    try:
        with closing(_open(path)) as db:
            return db.execute("SELECT documents, chunks FROM stats").fetchone() or (0, 0)
    except sqlite3.Error:
        logger.exception("Karar indeksi okunamadı")
        return 0, 0


_IGNORED = set("""
    ama benim ben beni bana bir birsey benimle daha gibi hangi hakkinda icin ile ilgili
    kadar karsi konusunda nasil nedir neler nelerdir nerede neden olan olarak olur
    misin mumkun sayili sadece var veya yok zaman gore varsa yapabilirim
    yapmaliyim haklarim alabilir miyim istiyorum gerekiyor ver verilir kime edebilir
    emsal ornek yargi karar karari kararlari kararlar ictihat mahkeme
    mahkemesi dava davasi davada davasinda dair acabilir hukuki anlat bul getir
    alinir sartlarda sartlari durumlarda sartlar ederim
""".split())

# Yanıtın biçimi ve kaynaklarıyla ilgili sözcükleri yalnızca arama kopyasından çıkar.
_INSTRUCTIONS = set("""
    lutfen kisaca kisa detayli ayrintili anlasilir sade acikla anlat aciklar
    anlatir ozet ozetle yaz sirala listele belirt goster gostererek orneklerle
    kaynak kaynaklari kaynaklar kaynagi kaynaklardan kaynaklarla atif atifli
    sunulan geciyor olcutler unsurlari gosteriyor
    cumle cumlede cumleyle cumleyi cumlelik gecme yanitla cevapla
""".split())


def focused_query(query: str) -> str:
    """Türkçe sözcükleri ve madde numaralarını koruyan ikinci, kısa arama."""
    # "Üç cümle" biçim isteği, "üç yıl" ise hukuki bilgi olabilir.
    text = re.sub(r"\b(?:en fazla\s+)?(?:bir|iki|üç|dört|beş|\d+)\s+cümle\w*", " ", query, flags=re.I)
    text = re.sub(r"\b(?:iddia\w*|talep\w*)\s+(?:ile|ve)\s+hük\w+\s+ayır\w*", " ", text, flags=re.I)
    words = []
    for word in re.findall(r"\w+", text):
        token = fold(word)
        if token in _IGNORED or token in _INSTRUCTIONS or token.startswith("kesit"):
            continue
        if len(token) < 3 and not token.isdigit() and token not in {"is", "ev", "su", "el", "ay"}:
            continue
        words.append(word)
    # Kısaltma tek başına yeni bir konuya dönüşmesin.
    return " ".join(words) if len(words) >= 2 else query


def query_terms(query: str) -> list[str]:
    # Kısa önekler Türkçe çekim ekleriyle aramayı sağlar. FTS sözdizimi kabul edilmez.
    tokens = _WORD.findall(fold(query))
    stems = ("isci", "kira", "fesh")
    return list(dict.fromkeys(
        next((stem for stem in stems if t.startswith(stem)), t[:5])
        for t in tokens if len(t) >= 3 and t not in _IGNORED and not t.isdigit()
    ))[:12]


def candidates(query: str, limit: int, *, focus: str | None = None) -> list[tuple[str, str, float, bool]]:
    """BM25 sırasındaki farklı kaynakları ve sorgu terimlerinin kapsanma oranını getir."""
    path = settings.case_index_path
    if not settings.case_index_enabled or not path.is_file():
        return []
    terms = query_terms(query)
    if not terms:
        return []
    match = " OR ".join(f'"{t}"*' for t in terms)
    # İki aramanın adaylarını aynı konu sözcüklerine göre değerlendir.
    terms = (query_terms(focus) if focus else []) or terms
    # Bir kanun kısaltması tek başına istenen maddeyi kanıtlamaz.
    article = re.search(r"\b(tck|tbk|hmk|tmk|ttk|iik|cmk|kvkk)\s*(?:m(?:adde)?\.?\s*)?(\d+)\b", fold(query))
    if article:
        code, number = article.groups()
        match = f'({match}) AND "{number}"'
        citation = re.compile(rf"\b{code}\b[^\d]{{0,15}}{number}\b")
    sql = """SELECT ref, body, terms FROM cases WHERE cases MATCH ?
             ORDER BY rank LIMIT ?"""
    hits = []
    seen = set()
    try:
        with closing(_open(path)) as db:
            for ref, body, words in db.execute(sql, (match, limit * 4)):
                if ref in seen or (article and not citation.search(words)):
                    continue
                tokens = _WORD.findall(words)
                matches = sum(any(word.startswith(t) for word in tokens) for t in terms)
                if matches < min(2, len(terms)):
                    continue
                seen.add(ref)
                # Üç ayrı terimin tamamı veya yan yana gelen iki terim güçlü eşleşmedir.
                strong_match = (len(terms) >= 3 and matches == len(terms)) or any(
                    a.startswith(x) and b.startswith(y)
                    for x, y in zip(terms, terms[1:])
                    for a, b in zip(tokens, tokens[1:])
                )
                hits.append((ref, body, matches / len(terms), strong_match))
    except sqlite3.Error:
        logger.exception("Karar araması kullanılamıyor, Chroma sonuçları korunuyor")
    # Eşit kapsamada SQLite'ın BM25 sırasını koru.
    hits.sort(key=lambda hit: (hit[2], hit[3]), reverse=True)
    return hits[:limit]
