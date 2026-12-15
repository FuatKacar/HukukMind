# HukukMind

HukukMind, Türkçe hukuk sorularına yanıt üretirken yerel metinlerde arama yapan bir araştırma uygulamasıdır. Arayüzde modelin yanıtı ile aramadan gelen metin parçalarını birlikte inceleyebilirsiniz.

**Bu sürüm Anayasa verisiyle gelir.** Karar metinleri isteğe bağlıdır. Temel kurulum için Git LFS, haricî bir karar veri seti veya mevcut bir indeks gerekmez.

> [!WARNING]
> Yalnızca yerel, tek kullanıcılı deneme içindir. Oturumlara erişimde kimlik doğrulaması yoktur. Uygulamayı internete veya ortak ağa açmayın. Gerçek kişisel veri ya da gizli belgeler girmeyin. Bağımlılıkların güvenlik güncellemelerini çalıştırmadan önce değerlendirin.

## Ne yapabilirsiniz?

- Gemini kullanmadan yerelde Anayasa araması yapabilirsiniz.
- Sohbette yanıtı üretildikçe okuyabilir, durdurabilir ve önceki konuşmalara dönebilirsiniz.
- İzinli karar metinleriniz varsa SQLite FTS5 ile adayları bulup çok dilli embedding modeli ile yeniden sıralayabilirsiniz.
- Kaynak kartlarını açarak modele sunulan parçaları inceleyebilirsiniz. Bir kartın görünmesi cevaptaki her iddianın o parçada doğrulandığı anlamına gelmez.

## Mimari

| Bileşen | Kullanılan teknoloji | Konum |
| --- | --- | --- |
| Arayüz | Next.js 16, React 19, TypeScript, Tailwind CSS, Zustand | [HukukMind/src](HukukMind/src) |
| API ve yanıt akışı | FastAPI, Server-Sent Events | [server.py](backend/server.py) |
| Arama | Chroma, Sentence Transformers, SQLite FTS5 | [retrieval.py](backend/retrieval.py) ve [case_index.py](backend/case_index.py) |
| Üretim | LangChain ve Google Gemini | [chat_service.py](backend/chat_service.py) |
| Sohbet geçmişi | PostgreSQL, SQLAlchemy, psycopg | [database.py](backend/database.py) |

## Hızlı başlangıç · Yalnızca yerel arama

Aşağıdaki komutlar PowerShell içindir. Python 3.11 veya 3.12 ile ayrı bir sanal ortam önerilir. İlk indekslemede [çok dilli MiniLM modeli](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) indirilir. Bu adım PostgreSQL veya Gemini anahtarı gerektirmez.

```powershell
git clone https://github.com/FuatKacar/HukukMind.git
cd HukukMind
python -m venv .venv
.\.venv\Scripts\Activate.ps1
cd backend
python -m pip install -r requirements.txt
python ingest.py --dataset anayasa --dry-run
python ingest.py --dataset anayasa
python query.py -q "Anayasa m. 36 neyi düzenler?"
```

İlk kontrolde 36. madde ve adil yargılanma hakkına ilişkin metin beklenir. `--dry-run` yazma yapmaz. `python ingest.py --dataset anayasa` mevcut Chroma koleksiyonunu sıfırlar. Başka projeyle aynı veri dizinini kullanmayın.

**Neden `--dataset anayasa`?** Parametresiz komut ayrıca `turkish_nli.jsonl` adlı haricî bir özet dosyası bekler. Bu özet dosyası ve karar arşivi depoya dahil edilmemiştir.

## Sohbeti yerelde çalıştırma

### 1. PostgreSQL ve Gemini

Çalışır bir PostgreSQL sunucusunda ayrı bir `hukukmind` veritabanı oluşturun. Örneğin sunucu yöneticisi `CREATE DATABASE hukukmind;` komutunu kullanabilir. Uygulamanın kendi tablolarını oluşturabilen yerel bir kullanıcıya ihtiyacı vardır.

Aynı PowerShell oturumunda, `backend` dizininde çalışın. SQLAlchemy 2.0 düz `postgresql://` bağlantısında psycopg2 seçebildiği için uyumlu sürücüyü de kurun. Sohbet havuzu psycopg 3 kullanır.

```powershell
python -m pip install psycopg2-binary
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

- `backend/.env` içinde `DATABASE_URL` değerini kendi yerel veritabanınıza göre düzenleyin.
- [Google AI Studio](https://aistudio.google.com/apikey) üzerinden aldığınız anahtarı yalnızca `GEMINI_API_KEY` alanına yazın. Anahtarları istemciye veya Git’e eklemeyin.
- Karar arşivi olmadan `CASE_INDEX_ENABLED=false` olarak kalsın.
- Varsayılan indeks konumu `backend/chroma_legal_db` dizinidir. `CHROMA_PERSIST_DIR` değerini değiştirirseniz aynı konuma yeniden indeksleme gerekir. Veritabanı dosyalarını bulut eşitleme klasörleri dışında tutun.

```powershell
python -m uvicorn server:app --host 127.0.0.1 --port 8000
```

### 2. Arayüz

[Node.js 20.9 veya üzeri](https://nextjs.org/docs/app/getting-started/installation) ve npm gerekir. İkinci bir terminal açın. Aşağıdaki komutları `README.md` dosyasının bulunduğu kökten başlatın.

```powershell
cd HukukMind
npm ci
npm run dev:frontend -- --hostname 127.0.0.1
```

Tarayıcıda [uygulamayı açın](http://127.0.0.1:3000). Arayüz `/api` isteklerini yerel 8000 portuna yönlendirir. [Durum kontrolü](http://127.0.0.1:8000/health) ve geliştirme ortamındaki [API belgeleri](http://127.0.0.1:8000/docs) üzerinden sunucuyu inceleyebilirsiniz.

## Veri kapsamı ve kaynaklar

### Anayasa

[anayasa_final.jsonl](backend/anayasa_final.jsonl) dosyası 2709 sayılı Türkiye Cumhuriyeti Anayasası’nın aranabilir metin kopyasıdır. 206 JSONL kaydı başlangıç bölümünü, ana ve geçici hükümleri ve değişiklik metinlerini içerir. Kayıt sayısı madde sayısını göstermez.

Kaynak kontrolü için [Adalet Bakanlığı mevzuat metnini](https://mevzuat.adalet.gov.tr/mevzuat/103165) kullanın. Resmî mevzuatın kullanımına ilişkin hüküm [5846 sayılı Kanun’un 31. maddesinde](https://agri.ktb.gov.tr/Eklenti/135532%2C5846-sayili-fikir-ve-sanat-eserleri-kanunupdf.pdf?0=#page=12) yer alır.

- Dosya otomatik güncellenmez. Geçmiş değişiklikler ve mülga hükümler metinde geçebilir.
- Bilinen ayrıştırma sorunları vardır. 71. madde 70’in içinde kalmıştır. 175–177. maddeler geçici hükümlerle aynı gruba düşebilir. Bu maddeler için resmî kaynağı kontrol edin.
- TBK, İş Kanunu ve TCK’nın tam metinleri bu depoda yer almaz.

### İsteğe bağlı karar araması

Uyumlu bir kaynak olarak [Turkish-NLI/legal_nli_TR_V1](https://huggingface.co/datasets/Turkish-NLI/legal_nli_TR_V1) veri kartını inceleyebilirsiniz. Kullanım koşullarını ve kişisel veri içeriğini ayrıca değerlendirin. Uygulama bu arşivi kendiliğinden indirmez.

Hazır dosyalarınız varsa `backend` altına `hukuk_veriseti0.jsonl`, `hukuk_veriseti1.jsonl`, `hukuk_veriseti2.jsonl` ve `hukuk_veriseti3.jsonl` adlarıyla koyun. Her dosya dolu olmalı ve her UTF-8 satırında bir JSON nesnesi bulunmalıdır. İndeksleyici yalnızca `premise` alanını okur. Örnek biçim şöyledir.

```json
{"premise":"Bu, dosya biçimini gösteren temsili bir karar metnidir."}
```

<details>
<summary>İsteğe bağlı olarak eğitim bölümünü dört JSONL dosyasına dönüştürme</summary>

Bu adım ağ trafiği ve birkaç GB boş disk gerektirebilir. Yalnızca kullanmaya yetkili olduğunuz verilerle çalışın. `backend` dizininde ayrı bir Python ortamına `python -m pip install datasets` ile dönüştürme paketini kurun. Aşağıdaki Python örneği yalnızca eğitim bölümünü okur. Çıktı dosyaları zaten varsa durur.

```python
from contextlib import ExitStack
from pathlib import Path
import json
from datasets import load_dataset

paths = [Path(f"hukuk_veriseti{i}.jsonl") for i in range(4)]
if any(path.exists() for path in paths):
    raise FileExistsError("Hedef dosyalardan biri zaten var.")
rows = load_dataset("Turkish-NLI/legal_nli_TR_V1", split="train", streaming=True)
with ExitStack() as stack:
    files = [stack.enter_context(p.open("x", encoding="utf-8")) for p in paths]
    for i, row in enumerate(rows):
        text = row["premise"].strip()
        if text:
            print(json.dumps({"premise": text}, ensure_ascii=False), file=files[i % 4])
```

İndirme yarım kalırsa eksik dosyaları indekslemeyin. Veri kartında belirtilen eğitim kümesinin tamamının işlendiğini kontrol edin. Test ve doğrulama bölümlerini kaynaklara eklemeyin.

</details>

Uygulamanın sanal ortamına dönün. `backend/.env` içinde `CASE_INDEX_ENABLED=true` ayarlayın. SQLite FTS5 desteği bulunan Python ile `backend` dizininde çalıştırın.

```powershell
python ingest.py --cases-only --dry-run
python ingest.py --cases-only
```

Sunucuyu yeniden başlatın. [İndeks istatistiklerinde](http://127.0.0.1:8000/stats) `case_documents` ve `case_chunks` değerlerini kontrol edin. Bu işlem Chroma koleksiyonunu sıfırlamaz. Metin kimlikleri mahkeme karar numarası yerine kullanılamaz.

## Testler

| Dizin | Komut |
| --- | --- |
| `backend` | `python -m unittest test_case_index` |
| `HukukMind` | `npm run lint` |
| `HukukMind` | `npm run typecheck` |
| `HukukMind` | `npm run build` |

## Gizlilik ve kullanım sınırları

Sohbet özelliği soruyu, yakın konuşma geçmişini ve seçilen belge parçalarını model sağlayıcısına iletir. Sorular, yanıtlar ve kaynak kartları PostgreSQL’e kaydedilir. Bazı geçersiz istekler günlüklerde görünebilir. Karar verisindeki otomatik maskeleme tam anonimlik sağlamaz. Model çağrısı olmadan arama yapmak için `query.py` veya `POST /retrieve` kullanın.

Yanıtlar hatalı, eksik ya da güncelliğini yitirmiş olabilir. Somut bir uyuşmazlıkta resmî metinleri kontrol edin ve yetkili bir hukukçudan destek alın.
