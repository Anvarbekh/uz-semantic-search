# Hujjatlardan ma'noviy qidiruv

O'zbekcha PDF hujjatlardan **ma'no bo'yicha** qidiradigan Django ilova. So'rovdagi so'zlar
matnda bo'lmasa ham, ma'nosi yaqin joy topiladi: fayl nomi, sahifa, parcha va o'xshashlik foizi.
Lotin va kirill yozuvidagi hujjatlar birga qidiriladi. Pullik API kalit kerak emas.

![ish haqi qanday hisoblanadi](docs/screenshots/1-ish-haqi.png)

## Ishga tushirish

Serverda faqat Docker kerak:

```bash
git clone https://github.com/Anvarbekh/uz-semantic-search.git
cd uz-semantic-search
docker compose up -d --build
```

Brauzerda: **http://SERVER_IP:8000**

- Birinchi build ~5 daqiqa: model (~1 GB) image ichiga yuklanadi, keyin internet kerak emas.
- ~2 GB RAM yetadi. Boshqa port: `PORT=8080 docker compose up -d --build`.
- Sinov uchun PDF'lar: `sample_docs/` papkasida.
- Testlar: `docker compose exec web python manage.py test`

## Qanday ishlaydi

1. **Yuklash.** PDF fon rejimida qayta ishlanadi, holati sahifada ko'rinadi: "Tayyor emas" → "Tayyor".
2. **Bo'laklash.** Har bir sahifa matni ~600 belgili bo'laklarga bo'linadi (gap chegarasida).
   Havolalar ro'yxati, raqamli jadvallar kabi "shovqin" tashlab yuboriladi.
3. **Bir xillashtirish.** Kirill yozuvi lotinga o'giriladi, `oʻ`, `o‘`, `o'` bitta belgiga keltiriladi.
   Shuning uchun lotincha so'rov kirillcha hujjatda ham topadi.
4. **Vektor.** Har bir bo'lak `intfloat/multilingual-e5-base` modeli bilan 768 ta sondan iborat vektorga
   aylanadi va PostgreSQL'ga (pgvector) yoziladi. Ma'nosi yaqin matnlarning vektorlari ham yaqin bo'ladi.
5. **Qidiruv.** So'rov ham vektorga aylanadi, pgvector ma'nosi eng yaqin bo'laklarni topadi.
   Har sahifadan eng yaxshi bo'lak qoladi va 10 ta natija o'xshashlik kamayish tartibida chiqadi.

**Nima uchun shunday:**

- **Faqat ma'no bo'yicha qidiruv**: topshiriq sharti, so'zlar boshqacha bo'lsa ham to'g'ri joyni topish.
- **multilingual-e5-base**: ochiq model, CPU'da ishlaydi, o'zbek tilini biladi, aynan qidiruv uchun o'qitilgan.
- **PostgreSQL + pgvector**: vektor va matn bitta bazada, qidiruv bitta SQL so'rov. Alohida vektor baza shart emas.
- **Alohida worker**: 100 sahifali PDF 1-2 daqiqa qayta ishlanadi, sahifa shuni kutib qolmaydi.

## O'xshashlik foizi qanday hisoblanadi

```
foiz = kosinus o'xshashligi × 100 = (1 − kosinus masofa) × 100
```

- **Kosinus o'xshashligi**: ikki vektor qanchalik bir yo'nalishda ekani (1 = ma'nosi bir xil).
  pgvector `<=>` operatori kosinus masofani beradi, o'xshashlik = 1 − masofa.
- Bu modelda foizlar tor oraliqda: to'g'ri javob ~82-88%, aloqasiz matn ~75-80%.
  Shuning uchun eng yaxshi natija 80% dan past bo'lsa, sahifa "Kuchli moslik topilmadi" deb ogohlantiradi.
- Sariq rang so'rovdagi so'z parchada aynan uchraganini ko'rsatadi. Bu faqat ko'rsatish uchun, natijalar tartibiga ta'sir qilmaydi.

## Sinov natijalari

Hujjatlar (`sample_docs/`): kirill yozuvidagi **Mehnat kodeksi** (206 bet) va 7 ta Vikipediya maqolasi.
Jami 267 bet, 1993 bo'lak. Bitta qidiruv ~40 ms.

| # | So'rov | 1-natija | Nimani ko'rsatadi |
|---|---|---|---|
| 1 | ish haqi qanday hisoblanadi | Ish_haqi.pdf, 1-bet, 87,6% | Keyin Mehnat kodeksining ish haqi bobi (kirillcha) |
| 2 | o'simliklar quyosh nuridan qanday oziqlanadi | Fotosintez.pdf, 3-bet, 82,4% | "fotosintez" so'zisiz topdi |
| 3 | homilador ayollarga beriladigan ta'til | Mehnat kodeksi, 162-bet, 82,4%; 2-o'rinda 403-modda (antenatal ta'til) | Lotincha so'rov, kirillcha javob |
| 4 | poytaxt aholisi soni | Toshkent.pdf, 10-bet, 83,9% | "Toshkent" so'zisiz topdi |
| 5 | davlat byudjetiga majburiy to'lovlar | Soliq.pdf, 1-bet, 82,6% | "soliq" so'zisiz topdi |
| 6 | nafaqaga chiqish yoshi | ❌ Pensiya.pdf faqat 9-o'rinda | Sinonim muammosi (pastda) |

**1. ish haqi qanday hisoblanadi** (yuqoridagi rasm)

**2. o'simliklar quyosh nuridan qanday oziqlanadi**

![2](docs/screenshots/2-fotosintez.png)

**3. homilador ayollarga beriladigan ta'til**

![3](docs/screenshots/3-homilador.png)

**4. poytaxt aholisi soni**

![4](docs/screenshots/4-poytaxt.png)

**5. davlat byudjetiga majburiy to'lovlar**

![5](docs/screenshots/5-soliq.png)

**6. nafaqaga chiqish yoshi (yaxshi ishlamagan holat)**

![6](docs/screenshots/6-xato-nafaqa.png)

## Qayerda yaxshi ishlamaydi va qanday yaxshilash mumkin

- **Sinonimlar.** Model "nafaqa" so'zi "pensiya" ma'nosida ekanini bilmaydi: 6-misolda Pensiya.pdf faqat
  9-o'rinda. "pensiya yoshi" deb yozilsa, 1-o'rinda chiqadi. Yechim: kattaroq model
  (`multilingual-e5-large`, `bge-m3`) yoki natijalarni qayta baholovchi reranker.
- **Bitta so'zli so'rov va imlo variantlari** ("budjet" / "byudjet"). Bitta so'zda kontekst kam, model
  adashadi. Yechim: kalit so'z qidiruvini qo'shish (gibrid qidiruv).
- **Skaner qilingan PDF** (rasm): matn yo'q, fayl "Xato" holatiga o'tadi. Yechim: OCR (Tesseract, o'zbek tili).
- **Jadval va ikki ustunli sahifalar**: matn tartibi buzilishi mumkin. Yechim: PyMuPDF yoki pdfplumber.
- **Foizlar bir-biriga yaqin** (80-88%). Yechim: reranker aniqroq ball beradi.
- **Juda ko'p hujjat**: hozir barcha vektorlar tekshiriladi, 100 mingdan ortiq bo'lakda pgvector HNSW indeksi kerak.

## Kod tuzilishi

```
search/text.py        matnni tozalash, kirill → lotin, bo'laklash
search/embeddings.py  matn → vektor (multilingual-e5)
search/ingest.py      PDF → bo'laklar → vektorlar → baza (fon worker)
search/services.py    qidiruv va o'xshashlik foizi
search/views.py       sahifalar: yuklash, ro'yxat, o'chirish, qidiruv
```
