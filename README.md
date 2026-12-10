# Hujjatlardan ma'noviy qidiruv

O'zbek tilidagi PDF kitob va qo'llanmalardan **ma'no bo'yicha** qidiradigan Django ilova.
"ish haqi qanday hisoblanadi" deb yozilsa, matnda aynan shu so'zlar bo'lmasa ham,
maosh hisoblash tartibi yozilgan joy topiladi: qaysi faylda, nechanchi sahifada, qaysi parchada
va so'rovga necha foiz o'xshash.

![Qidiruv natijasi](docs/screenshots/1-ish-haqi.png)

- Python 3.12, Django 5, PostgreSQL 17 + pgvector
- Ochiq model `intfloat/multilingual-e5-base`, pullik API kalit kerak emas, CPU'da ishlaydi
- Lotin va kirill yozuvidagi hujjatlar bir xil qidiriladi
- Ishga tushirish bitta buyruq: `docker compose up -d --build`

---

## 1. Ishga tushirish

Serverda faqat **Docker** va **Docker Compose v2** kerak. Python kutubxonalari, model va
ma'lumotlar bazasi qo'lda o'rnatilmaydi, hammasi konteyner ichida.

```bash
git clone https://github.com/Anvarbekh/uz-semantic-search.git
cd uz-semantic-search
docker compose up -d --build
```

Keyin brauzerda oching: **http://SERVER_IP:8000**

- Birinchi build 5 daqiqacha davom etadi: PyTorch (CPU) va ~1.1 GB model yuklab olinib,
  image ichiga joylanadi. Shundan keyin ilova internetsiz ishlaydi.
- Kerakli resurs: ~2 GB RAM (o'lchangan: web 0,7 GB, worker 0,9 GB, baza 0,1 GB), ~5 GB disk.
- Sinash uchun tayyor hujjatlar: `sample_docs/` papkasidagi 8 ta PDF (sahifa orqali yuklang).

| Buyruq | Nima qiladi |
|---|---|
| `docker compose logs -f worker` | Hujjatlar qayta ishlanishini kuzatish |
| `docker compose exec web python manage.py test` | Testlarni ishga tushirish (25 ta) |
| `docker compose down` | To'xtatish (ma'lumotlar saqlanadi) |
| `docker compose down -v` | To'xtatish va barcha ma'lumotni o'chirish |

Sozlamalar (ixtiyoriy, muhit o'zgaruvchilari orqali):

| O'zgaruvchi | Standart qiymat | Izoh |
|---|---|---|
| `PORT` | `8000` | Masalan: `PORT=8080 docker compose up -d --build` |
| `DJANGO_ALLOWED_HOSTS` | `*` | Haqiqiy domen bilan cheklash uchun |
| `DJANGO_SECRET_KEY` | har ishga tushganda tasodifiy | Ilovada login yo'q, shuning uchun majburiy emas |
| `POSTGRES_PASSWORD` | `search` | Baza porti tashqariga ochilmagan |

---

## 2. Yondashuv va nima uchun aynan shu

```
Yuklash:  PDF ──► Document (status: "Tayyor emas") ──► navbat
Worker:   PDF ──► sahifalar matni (pypdf) ──► tozalash ──► ~600 belgili bo'laklar
              ──► kirill → lotin, apostroflar bir xil ──► multilingual-e5 ──► 768 ta sondan iborat vektor
              ──► PostgreSQL (pgvector) ──► status: "Tayyor"
Qidiruv:  so'rov ──► xuddi shu normallashtirish ──► vektor ──► kosinus masofa bo'yicha eng yaqin bo'laklar
              ──► har sahifadan eng yaxshi bittasi ──► 10 ta natija, o'xshashlik kamayish tartibida
```

| Qaror | Nima uchun |
|---|---|
| **Kalit so'z emas, vektor (embedding) qidiruv** | Topshiriqning asosiy talabi: so'zlar boshqa, ma'no bir xil bo'lsa ham topish. Model matnni ma'nosini ifodalovchi vektorga aylantiradi; ma'nosi yaqin matnlarning vektorlari ham yaqin bo'ladi. |
| **`intfloat/multilingual-e5-base` modeli** | Ochiq (MIT litsenziya), API kalitsiz, CPU'da ishlaydi. ~100 tilda, jumladan o'zbek tilida o'qitilgan va aynan **qidiruv** uchun tayyorlangan (`query:` / `passage:` prefikslari bilan). `small` versiyasi sifatda bo'shroq, `large` esa CPU'da 2-3 baravar sekin va xotirani ko'p oladi. |
| **PostgreSQL + pgvector** | Vektorlar va metama'lumot (fayl, sahifa, matn) bitta bazada, qidiruv bitta SQL so'rov: `ORDER BY embedding <=> :savol LIMIT 50`. 6-7 hujjat (~2-5 ming bo'lak) uchun aniq (exact) qidiruv millisekundlar oladi; hajm o'ssa, pgvector'ning HNSW indeksini qo'shish kifoya. Alohida vektor baza kerak emas. |
| **Bo'laklash: ~600 belgi, gap chegarasida, 120 belgi ustma-ust** | Butun sahifa juda keng (ma'no "suyulib" ketadi), bitta gap juda tor (kontekst yo'qoladi). Ustma-ust qism javob ikki bo'lak chegarasiga tushib qolsa ham uni yo'qotmaydi. Bo'lak hech qachon sahifadan chiqmaydi, shuning uchun sahifa raqami doim aniq. |
| **Kirill → lotin va apostroflarni bir xillashtirish** | O'zbek hujjatlari ikki yozuvda bo'ladi, `o'`, `oʻ`, `o‘` esa turli belgilar. Model "Ўзбекистон" va "Oʻzbekiston"ni bir xil ko'rishi uchun ikkalasi ham bitta shaklga keltiriladi. Natijada lotincha so'rov kirillcha Mehnat kodeksidan javob topadi (pastdagi 1, 3, 6-misollar). |
| **Fon rejimidagi worker** | 100 sahifali PDF'ni qayta ishlash CPU'da 1-2 daqiqa oladi. Sahifa kutib qolmasligi uchun bu ishni alohida jarayon bajaradi, foydalanuvchi esa holatni ("Tayyor emas" → "Tayyor") sahifani yangilamasdan ko'radi. Navbat sifatida Redis/Celery emas, baza ishlatiladi: `SELECT ... FOR UPDATE SKIP LOCKED`. Shu sababli `docker compose up --scale worker=2` bilan workerlarni ko'paytirsa ham bitta fayl ikki marta olinmaydi. |
| **Har sahifadan bitta natija** | Bir sahifaning qo'shni bo'laklari ko'pincha birga mos keladi. 10 ta natija 10 ta turli joyni ko'rsatishi uchun har sahifadan eng yaxshi bo'lak qoldiriladi. |
| **pypdf** | Sof Python, yengil, matnli PDF'lar uchun yetarli. |
| **Docker Compose** | Topshiriq sharti: bir-ikki buyruq bilan, kutubxona va bazani qo'lda o'rnatmasdan ishga tushishi kerak. Model image ichiga oldindan yuklangan. |

---

## 3. O'xshashlik foizi qanday hisoblanadi

1. Model har bir bo'lak va so'rovni vektorga aylantiradi, vektor uzunligi 1 ga keltiriladi.
2. Ikki vektor orasidagi **kosinus o'xshashligi** hisoblanadi: `cos = A · B` (uzunligi 1 bo'lgani uchun oddiy skalyar ko'paytma).
3. pgvector `<=>` operatori **kosinus masofani** qaytaradi: `masofa = 1 − cos`.
4. **Foiz = (1 − masofa) × 100 = cos × 100**, bir xona aniqlikda. Natijalar shu son kamayishi tartibida chiqadi.

**Muhim:** e5 modellarida bu son tor oraliqda bo'ladi (model shunday o'qitilgan). Bizning sinovlarda
to'g'ri javoblar 82-88%, bog'liq bo'lmagan matn esa 75-80% atrofida chiqdi. Shuning uchun 80%
"80% to'g'ri" degani emas: foiz mutlaq baho emas, nisbiy ko'rsatkich, asosiysi natijalarning **tartibi**.

---

## 4. Sinov: o'z hujjatlarimizda 7 ta so'rov

Hujjatlar (`sample_docs/`): O'zbekiston Respublikasining **Mehnat kodeksi** (kirill yozuvida, 206 sahifa,
lex.uz'dan) va Vikipediyadagi 7 ta maqola: Ish haqi, Soliq, Pensiya, Toshkent, Amir Temur,
Fotosintez, Internet. Jami 267 sahifa, 2074 bo'lak. Bitta qidiruv ~40 ms.

| # | So'rov | 1-natija | Nimani ko'rsatadi |
|---|---|---|---|
| 1 | ish haqi qanday hisoblanadi | Ish_haqi.pdf, 1-sahifa, 87,6%; keyin Mehnat kodeksi, 93-sahifa, "15-боб. Меҳнатга ҳақ тўлаш" | Topshiriqdagi misol; lotincha so'rov kirillcha matnni topadi |
| 2 | o'simliklar quyosh nuridan qanday oziqlanadi | Fotosintez.pdf, 3-sahifa, 82,4% (top-3 to'liq shu fayl) | So'rovda "fotosintez" so'zi yo'q, faqat ma'no |
| 3 | homilador ayollarga beriladigan ta'til | Mehnat kodeksi, 162-sahifa ("ҳомиладор аёллар"), 2-o'rinda 403-modda "антенатал таътил" | Lotin → kirill, sinonimlar |
| 4 | davlat byudjetiga majburiy to'lovlar | Soliq.pdf, 1-sahifa, 82,6% | "soliq" so'zi so'rovda yo'q |
| 5 | poytaxt aholisi soni | Toshkent.pdf, 10-sahifa, 83,9% | "Toshkent" so'zi so'rovda yo'q |
| 6 | меҳнат таътили неча кун | Mehnat kodeksi, 89-sahifa, 84,7% ("ўн тўрт календарь кундан кам бўлмаслиги керак") | Kirillcha so'rov |
| 7 | nafaqaga chiqish yoshi | ❌ Pensiya.pdf faqat 9-o'rinda | Muvaffaqiyatsiz misol, pastda tahlil qilingan |

**1. ish haqi qanday hisoblanadi**

![1](docs/screenshots/1-ish-haqi.png)

**2. o'simliklar quyosh nuridan qanday oziqlanadi**

![2](docs/screenshots/2-fotosintez.png)

**3. homilador ayollarga beriladigan ta'til**

![3](docs/screenshots/3-homilador.png)

**4. davlat byudjetiga majburiy to'lovlar**

![4](docs/screenshots/4-soliq.png)

**5. poytaxt aholisi soni**

![5](docs/screenshots/5-poytaxt.png)

**6. меҳнат таътили неча кун**

![6](docs/screenshots/6-kirill.png)

**7. nafaqaga chiqish yoshi (yaxshi ishlamagan holat)**

![7](docs/screenshots/7-nafaqa-xato.png)

Model "nafaqa" so'zi "pensiya" ma'nosida ekanini bilmaydi: Pensiya.pdf faqat 9-10-o'rinda.
Xuddi shu savol "pensiya yoshi" deb yozilsa, Pensiya.pdf'ning 7 ta sahifasi birinchi 7 o'rinni egallaydi.

Hujjatlar ro'yxati va holati:

![Hujjatlar](docs/screenshots/0-hujjatlar.png)

---

## 5. Qayerda yaxshi ishlamaydi va qanday yaxshilash mumkin

| Holat | Sabab | Yaxshilash |
|---|---|---|
| **Kam uchraydigan sinonimlar** ("nafaqa" = "pensiya") | O'zbek tili modelning o'qitish ma'lumotida kam | Kattaroq model (`multilingual-e5-large`, `BAAI/bge-m3`); o'zbekcha savol-javob juftliklarida fine-tuning; sinonimlar lug'ati |
| **Aniq atamalar, raqamlar, modda raqami** ("243-modda"), ismlar | Embedding ma'noni yaxshi, aniq so'zni esa kuchsiz ushlaydi | **Gibrid qidiruv**: PostgreSQL full-text (yoki BM25) + vektor, natijalarni RRF bilan birlashtirish |
| **Foizlar bir-biriga yaqin** (80-88%) | e5 o'xshashlikni tor oraliqqa siqadi | Cross-encoder **reranker** (`BAAI/bge-reranker-v2-m3`): birinchi 50 ta nomzodni qayta baholaydi, tartib ham, foiz ham aniqroq bo'ladi |
| **Skaner qilingan PDF** (rasm) | Ichida matn yo'q | Hozir "Xato: matn topilmadi" holati ko'rsatiladi. Yechim: matnsiz sahifalar uchun OCR (Tesseract, `uzb` va `uzb_cyrl`) |
| **Katta hujjat ustunlik qiladi** | Noaniq so'rovda 1559 bo'lakli kodeks kichik maqolalarni bosib ketadi | Natijalarni hujjatlar bo'yicha diversifikatsiya qilish, bitta fayldan maksimal N natija |
| **Jadvallar, ikki ustunli sahifa, adabiyotlar ro'yxati, havolalar** | Matn ajratishda tartib buziladi, "shovqinli" bo'laklar paydo bo'ladi | Layout'ni tushunadigan parser (PyMuPDF, pdfplumber), sarlavha/kolontitul va havola bo'limlarini filtrlash |
| **Javob sahifa chegarasida bo'linib qolsa** | Bo'lak sahifadan chiqmaydi | Sahifalararo ustma-ust bo'lak (boshlang'ich sahifa raqamini saqlagan holda) |
| **Ajratib ko'rsatish (highlight)** | Faqat so'rov va matn bir yozuvda bo'lsa ishlaydi | Belgilashni lotinlashtirilgan matn ustida qilish |
| **Indekslash tezligi** | CPU'da ~10 bo'lak/s (206 sahifa ≈ 2,5 daqiqa) | `--scale worker=N`, ONNX/kvantlangan model yoki GPU |

---

## 6. Qo'shimcha imkoniyatlar

- Lotin va kirill yozuvidagi hujjat va so'rovlar o'zaro qidiriladi.
- Natija ustiga bosilsa, PDF aynan o'sha sahifada ochiladi (`#page=N`).
- So'rov so'zlari parchada sariq bilan belgilanadi (o'zbekcha qo'shimchalarni hisobga olib: maosh → maoshi, maoshlar).
- Holat sahifani yangilamasdan yangilanadi: Navbatda → Qayta ishlanmoqda → Tayyor / Xato.
- Bir vaqtda bir nechta fayl yuklash; tekshiruv: faqat PDF, hajm chegarasi, haqiqiy PDF imzosi (`%PDF-`).
- Buzuq, parolli yoki skaner qilingan PDF tushunarli xato xabari bilan "Xato" holatiga o'tadi; worker to'xtab qolmaydi.
- Worker ishlayotgan paytda o'chib qolsa, 15 daqiqadan keyin fayl avtomatik qayta navbatga qo'yiladi.
- 25 ta test (haqiqiy PostgreSQL + pgvector bilan).

---

## 7. Loyiha tuzilmasi

```
config/settings.py          sozlamalar (baza, model, bo'lak o'lchami)
search/models.py            Document (fayl, holat) va Chunk (sahifa, matn, vektor)
search/text.py              matnni tozalash, kirill → lotin, apostroflar, bo'laklash
search/embeddings.py        matn → vektor (multilingual-e5, mean pooling)
search/ingest.py            PDF → bo'laklar → vektorlar → baza; navbatdan olish
search/services.py          qidiruv: kosinus masofa, har sahifadan bitta natija
search/views.py             sahifa, yuklash, o'chirish, PDF'ni ochish
search/management/commands/run_worker.py   fon worker
search/tests/               testlar
Dockerfile, docker-compose.yml             db, migrate, web, worker
```
