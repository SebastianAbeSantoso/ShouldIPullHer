# ShouldIPullHer

Cari tahu efek kemampuan, Psyche, dan Motive di *Silver Palace* sebelum memutuskan siapa yang ingin kamu *pull*. ShouldIPullHer menampilkan deskripsi asli beserta sumbernya lewat terminal. Kamu bisa mencari dengan pertanyaan seperti “Siapa yang dapat memperkuat serangan Ignis Cinderella?” atau menyaring Motive berdasarkan kelas dan jumlah bintang.

## Mulai di Windows

Gunakan Python 3.12 dan PowerShell dari direktori utama proyek. Repositori sudah menyertakan [data 19 Desember 2026](#data-karakter).

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py verify --snapshot 2026-12-19
```

## Pencarian cepat

```powershell
python main.py build --snapshot 2026-12-19
python main.py search --snapshot 2026-12-19 "How much Rage does Rex gain from Dashing Cleave?" --top-k 1 --full
```

Pada penggunaan pertama, `build` mengunduh [MiniLM dan tokenizer](https://huggingface.co/Xenova/all-MiniLM-L6-v2/tree/751bff37182d3f1213fa05d7196b954e230abad9) ke `models/` dan memeriksa SHA-256 kedua berkas. Setelah itu, `search` dan `graph` berjalan di CPU tanpa internet atau kunci API. Tambahkan `--offline` pada `build` untuk memakai model yang sudah tersimpan.

## Contoh pencarian

### Berapa Rage yang didapat Rex dari Dashing Cleave?

```powershell
python main.py search --snapshot 2026-12-19 "How much Rage does Rex gain from Dashing Cleave?" --top-k 1 --full
```

Pada data 19 Desember, deskripsi menyebut **16 Rage saat serangan mengenai musuh**.

- `--top-k` membatasi jumlah hasil. Nilai bawaannya 10.
- `--full` menampilkan teks dan URL sumber agar kamu bisa memeriksa syarat efek.

### Siapa yang bisa memperkuat serangan Ignis Cinderella?

Cari deskripsi yang relevan, lalu periksa efek Ultimate Cinderella dan bonus Ignis yang berlaku untuk tim.

```powershell
python main.py search --snapshot 2026-12-19 "Siapa yang dapat memperkuat serangan Ignis Cinderella?"
python main.py graph --snapshot 2026-12-19 --node skill:cinderella.ultimate --relation HAS_EFFECT --full
python main.py graph --snapshot 2026-12-19 --node damage:ignis --incoming --relation BOOSTS --target team --full
```

Relasi `DEALS` menunjukkan jenis kerusakan yang dihasilkan Cinderella. Untuk mencari pemberi bonus, ikuti relasi `BOOSTS` yang masuk ke `damage:ignis` dan batasi penerimanya dengan `--target team`.

Salah satu contohnya adalah [pasif Red Rose](https://silverpalace.life/database/skills/#skill-15045). Saat ledakan *Rose Bloom* mengenai musuh, seluruh tim memperoleh bonus kerusakan Ignis sebesar **2% per lapis selama 50 detik**, maksimal lima lapis.

### Motive bintang empat apa saja yang cocok dengan kelas Rex?

```powershell
python main.py graph --snapshot 2026-12-19 --node char:rex --relation HAS_CLASS
python main.py graph --snapshot 2026-12-19 --node class:hero --incoming --relation HAS_CLASS --kind motive --rarity 4 --full
```

Rex termasuk kelas Hero. Pada data 19 Desember, enam Motive memenuhi kedua syarat. Bandingkan pemicu efek dan tingkat *Attunement* masing-masing sebelum memilih.

## Data karakter

Versi [19 Desember 2026](data/2026-12-19/) memuat empat katalog dari [SilverPalace.life](https://silverpalace.life/). Setiap baris JSONL menyimpan satu entri beserta ID dan URL sumber.

| Katalog | Entri | Isi |
| --- | ---: | --- |
| [Karakter](data/2026-12-19/characters.jsonl) | 20 | Profil, kelas, elemen, dan kelangkaan |
| [Kemampuan](data/2026-12-19/skills.jsonl) | 100 | Jenis, nama, dan deskripsi utuh |
| [Psyche](data/2026-12-19/psyche.jsonl) | 120 | Enam simpul per karakter beserta efeknya |
| [Motive](data/2026-12-19/motives.jsonl) | 71 | Kelas, kelangkaan, statistik, dan efek untuk lima tingkat Attunement |

Jalankan `python main.py fetch` untuk mengambil data terbaru. Program memakai tanggal lokal sebagai nama versi dan menyimpan halaman di `refresh/<tanggal>/`. Jika unduhan terputus, ulangi perintah pada hari yang sama. Untuk mengolah halaman yang sudah tersimpan, gunakan `python main.py fetch --offline --snapshot 2026-12-19` dengan tanggal yang sesuai.

`verify` memeriksa berkas, jumlah entri, ID, dan hubungan antarkatalog tanpa mengakses situs. Program menolak menimpa versi data dengan isi yang berbeda. Setelah mengambil data baru, gunakan tanggal tersebut pada `--snapshot` saat menjalankan `build`, `search`, dan `graph`.

## Teknologi dan dasar metode

| Fungsi | Cara kerja | Rujukan |
| --- | --- | --- |
| Validasi data | Pydantic memeriksa setiap entri. pandas memeriksa ID ganda, hubungan pemilik, dan kelengkapan katalog. | [McKinney (2010)](https://proceedings.scipy.org/articles/proceedings-2010.pdf#page=63) |
| Pencarian semantik | [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) berjalan melalui ONNX Runtime. FAISS `IndexFlatIP` mengurutkan vektor 384 dimensi yang telah dinormalisasi berdasarkan kemiripan kosinus. | [Sentence-BERT](https://aclanthology.org/D19-1410/), [The Faiss Library](https://arxiv.org/abs/2401.08281) |
| Penelusuran graf | Pola frasa menautkan efek dari deskripsi utuh ke potongan sumber. NetworkX menyimpan relasi antarkarakter, kemampuan, efek dan bukti. | [Odinson](https://aclanthology.org/2020.lrec-1.267/), [KG²RAG](https://aclanthology.org/2025.naacl-long.449/) |

### Membaca hasil indeks

Indeks 19 Desember memuat 311 entri dan 327 potongan. Di `indexes/<tanggal>/`, buka `review.jsonl` untuk melihat entri yang belum diproses, kalimat yang belum terpetakan, dan keluaran yang gagal diperiksa. Gunakan `--full` untuk memeriksa penerima, durasi, dan pemicu efek pada sumber asli. Program bisa salah mengaitkan angka dengan efek meskipun angka tersebut ada di dalam teks.

| Berkas | Isi |
| --- | --- |
| `evidence.jsonl` | ID, judul, teks, posisi dalam deskripsi, dan URL sumber tiap potongan |
| `vectors.faiss` dan `row_ids.json` | Vektor dan pemetaan nomor baris ke ID bukti |
| `graph.json` | Simpul dan relasi beserta ID bukti pendukung |
| `manifest.json` | Versi data, konfigurasi model, jumlah entri yang diproses, dan sidik berkas |
