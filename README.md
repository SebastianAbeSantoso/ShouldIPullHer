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

Pilih cara menyiapkan indeks sesuai kebutuhanmu.

| Tujuan | Cara |
| --- | --- |
| Mencari teks dan menyaring Motive tanpa menjalankan Gemma | [Pencarian cepat](#pencarian-cepat) |
| Menelusuri efek seluruh katalog dengan GPU Colab | [Ekstraksi di Colab](#ekstraksi-di-colab) |
| Memilih entri dan menjalankan Gemma di komputer sendiri | [Ekstraksi lokal](#ekstraksi-lokal) |

Jika sudah punya indeks untuk versi data ini, langsung ke [contoh pencarian](#contoh-pencarian). **Setiap perintah `build` mengganti indeks untuk tanggal yang dipilih.** Cadangkan folder `indexes/<tanggal>/` jika ingin menyimpan hasil sebelumnya.

### Pencarian cepat

```powershell
python main.py build --snapshot 2026-12-19 --allow-partial
python main.py search --snapshot 2026-12-19 "How much Rage does Rex gain from Dashing Cleave?" --parent --top-k 1 --full
```

Pada penggunaan pertama, `build` mengunduh [MiniLM dan tokenizer](https://huggingface.co/Xenova/all-MiniLM-L6-v2/tree/751bff37182d3f1213fa05d7196b954e230abad9) ke `models/` dan memeriksa SHA-256 kedua berkas. Setelah itu, `search` dan `graph` berjalan di CPU tanpa internet atau kunci API. Tambahkan `--offline` pada `build` untuk memakai model yang sudah tersimpan.

Dengan `--allow-partial`, seluruh teks dapat dicari meskipun Gemma belum memproses semua entri. Kelas, elemen, pemilik kemampuan, dan tingkat Psyche berasal langsung dari katalog. Relasi efek seperti bonus untuk tim hanya tersedia untuk efek yang berhasil diekstrak. Jika graf parsial tidak menampilkan suatu efek, periksa deskripsi aslinya dengan `search --full`.

### Ekstraksi di Colab

1. Buka [extractl.ipynb](extractl.ipynb) di Google Colab, pilih GPU T4 atau L4, lalu jalankan semua sel.
2. Hubungkan Google Drive saat diminta. Notebook menjalankan [Gemma 4 E4B IT](https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF) dengan llama.cpp untuk membaca 100 kemampuan, 120 Psyche, dan 71 Motive. Jika sesi terputus, jalankan ulang dengan Drive yang sama untuk melanjutkan.
3. Unduh ZIP dari `MyDrive/ShouldIPullHer/2026-12-19/menu-v3/`. Folder ini memisahkan hasil baru dari ekstraksi lama. Periksa `extraction-summary.json` untuk melihat cakupan dan entri yang belum memiliki efek. Arsip juga berisi indeks, hasil ekstraksi, dan MiniLM. Cadangkan indeks lokal sebelum mengekstrak ke direktori utama proyek dengan versi data yang sama.

Untuk membangun ulang indeks dari hasil Colab, atur `EFFECTS_MODEL=gemma-4-E4B-it-Q4_K_M` di `.env` dan gunakan alamat server bawaan.

### Ekstraksi lokal

Jalankan [llama.cpp](https://github.com/ggml-org/llama.cpp/releases) di terminal terpisah dengan [Gemma 3 4B IT](https://huggingface.co/unsloth/gemma-3-4b-it-GGUF).

```powershell
llama-server -hf unsloth/gemma-3-4b-it-GGUF:Q4_K_M --alias gemma-3-4b-it-Q4_K_M --host 127.0.0.1 --port 19875 -c 4096 --parallel 1
```

Jika bobot sudah tersedia, ganti `-hf unsloth/gemma-3-4b-it-GGUF:Q4_K_M` dengan `-m models/gemma-3-4b-it-Q4_K_M.gguf`. Setelah server siap, kembali ke terminal proyek. Gunakan `--record` untuk memilih entri yang ingin diperiksa.

```powershell
python main.py extract --snapshot 2026-12-19 --record red-rose.passive --record cinderella.ultimate
python main.py build --snapshot 2026-12-19 --allow-partial
```

Untuk memproses seluruh katalog, jalankan kedua perintah berikut.

```powershell
python main.py extract --snapshot 2026-12-19
python main.py build --snapshot 2026-12-19
```

Untuk melihat pilihan yang diterima Gemma tanpa memuat model, jalankan perintah berikut.

```powershell
python main.py extract --snapshot 2026-12-19 --record red-rose.passive --preview
```

Program menyusun menu dari istilah pada deskripsi. Contohnya, pasif Red Rose menyediakan `DEALS damage:ignis` dan `BOOSTS damage:ignis`. Gemma memilih satu pasangan per efek. Pada server llama.cpp lokal, skema JSON membatasi pilihan, nomor kalimat, penerima dan nilai yang tersedia. Program memeriksa kembali setiap pilihan terhadap kalimat yang dikutip. Efek yang tidak didukung masuk ke `review.jsonl`. Periksa sumber untuk memastikan arti pemicu dan penerima.

Notebook meminta satu respons per entri dengan `--single-pass`. Jika dijalankan ulang, entri yang sudah tersimpan akan dilewati. Angka pada `Lv. 3` atau urutan serangan menunjukkan kondisi. Batas sumber daya dan petunjuk tombol tersimpan di atribut `context` pada simpul sumber bersama ID bukti. Kalimat yang juga menjelaskan perubahan tetap diperiksa untuk ekstraksi efek. Periksa usulan yang belum lolos di `review.jsonl`.

Daftar istilah, variasi ejaan dan pasangan relasi ada di `app/choices.py`. Misalnya, `BOOSTS stat:skill-dmg` menunjukkan peningkatan kerusakan Skill, sedangkan `GAINS resource:rage` menunjukkan perolehan Rage. Jika mekanik baru belum ada dalam menu, tambahkan istilahnya dan periksa hasil `--preview` sebelum mengekstrak ulang.

`extract` menyimpan hasil per entri di `cache/effects/`. Hasil digunakan kembali jika model, alamat server, prompt, skema dan teks sumber cocok. Gunakan `--refresh` bersama `--record` untuk mengulang satu entri. Jalankan `build` kembali agar perubahan muncul di graf.

`build --offline` dapat memvalidasi ulang cache lama yang sesuai dengan instruksi awal tanpa menjalankan Gemma. Jika kedua versi tersedia, program mengutamakan hasil dengan menu. Jumlah entri lama tercatat pada `extraction.legacy_records` dalam manifest indeks. Perintah `extract` memakai menu baru dan dapat memicu inferensi ulang meskipun cache lama tersedia.

Untuk server lain yang mendukung Chat Completions, salin [.env.example](.env.example) ke `.env` dan sesuaikan `EFFECTS_BASE_URL`, `EFFECTS_MODEL`, serta `EFFECTS_API_KEY` jika diperlukan. Alamat bawaan adalah `http://127.0.0.1:19875/v1`. Program hanya memakai `NVIDIA_API_KEY` untuk `https://integrate.api.nvidia.com/v1`.

## Contoh pencarian

### Penelusuran dengan perencana

Perintah `retrieve` menyusun bukti untuk satu pertanyaan. Contoh berikut memutar ulang tindakan tanpa server model. Gunakan indeks yang memuat efek Cinderella dan Red Rose.

```powershell
python main.py retrieve --snapshot 2026-12-19 "Siapa yang dapat memperkuat serangan Ignis Cinderella?" --top-k 3 --action "expand char:cinderella DEALS>BOOSTS" --json
python main.py retrieve --snapshot 2026-12-19 "Motive bintang 4 untuk Rex P2" --action "expand char:rex HAS_CLASS"
```

Tanpa `--action`, model pada `PLANNER_BASE_URL` memilih tindakan dari menu. Atur `PLANNER_MODEL` dan, bila diperlukan, `PLANNER_API_KEY` di `.env`. Konfigurasi ini terpisah dari ekstraksi. Opsi `--json` menampilkan tindakan, ID, sumber, jalur graf dan alasan berhenti. Periksa `reason` dan `partial` sebelum memakai hasil. Keluaran berupa teks sumber yang masih perlu ditafsirkan.

FAISS menghitung peringkat sekali. Lima hasil pertama tersedia di awal. `next_batch` membuka sisanya hingga sepuluh hasil. `expand` mengambil bukti terkait dari karakter atau hasil pencarian yang sudah dibuka. `stop` mengakhiri penelusuran. Batasnya lima keputusan. Gunakan `--budget` untuk mengubah batas 2.048 token bukti yang dihitung dengan tokenizer MiniLM. Setelah perluasan, program mengutamakan kelompok bukti dari jalur yang dipilih dan menjaga pasangan serangan dan bonus tetap bersama.

### Berapa Rage yang didapat Rex dari Dashing Cleave?

```powershell
python main.py search --snapshot 2026-12-19 "How much Rage does Rex gain from Dashing Cleave?" --parent --top-k 1 --full
```

Pada data 19 Desember, deskripsi menyebut **16 Rage saat serangan mengenai musuh**. Hasil `[rex.basic] via [rex.basic.2]` berarti pencarian menemukan potongan kedua dan menampilkan seluruh deskripsi serangan dasar Rex.

- `--parent` menampilkan setiap deskripsi induk sekali, diurutkan berdasarkan skor potongan terbaiknya.
- `--top-k` membatasi jumlah hasil. Nilai bawaannya 10.
- `--full` menampilkan teks dan URL sumber agar kamu bisa memeriksa syarat efek.

### Siapa yang bisa memperkuat serangan Ignis Cinderella?

Cari deskripsi yang relevan, lalu periksa efek Ultimate Cinderella dan bonus Ignis yang berlaku untuk tim. Dua perintah `graph` berikut memakai hasil [ekstraksi efek](#ekstraksi-lokal).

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

`verify` memeriksa berkas, jumlah entri, ID, dan hubungan antarkatalog tanpa mengakses situs. Program menolak menimpa versi data dengan isi yang berbeda. Setelah mengambil data baru, gunakan tanggal tersebut pada `--snapshot` saat menjalankan `extract`, `build`, `search`, dan `graph`.

## Teknologi dan dasar metode

| Fungsi | Cara kerja | Rujukan |
| --- | --- | --- |
| Validasi data | Pydantic memeriksa setiap entri. pandas memeriksa ID ganda, hubungan pemilik, dan kelengkapan katalog. | [McKinney (2010)](https://proceedings.scipy.org/articles/proceedings-2010.pdf#page=63) |
| Pencarian semantik | [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) berjalan melalui ONNX Runtime. FAISS `IndexFlatIP` mengurutkan vektor 384 dimensi yang telah dinormalisasi berdasarkan kemiripan kosinus. | [Sentence-BERT](https://aclanthology.org/D19-1410/), [The Faiss Library](https://arxiv.org/abs/2401.08281) |
| Pencarian deskripsi lengkap | MiniLM membaca potongan hingga 256 token termasuk judul. FAISS menemukan potongan yang relevan, lalu `--parent` menyatukan teks berdasarkan ID entri. | [H-RAG](https://arxiv.org/abs/2605.00631) |
| Ekstraksi dan penelusuran graf | Gemma membaca entri utuh dan mengusulkan efek beserta kalimat pendukung. Python memeriksa keluaran dan menautkan relasi ke sumber. NetworkX menyimpan graf yang bisa ditelusuri lewat `graph`. | [KG²RAG](https://aclanthology.org/2025.naacl-long.449/) |

### Membaca hasil indeks

Indeks 19 Desember memuat 311 entri dan 327 potongan. Di `indexes/<tanggal>/`, buka `review.jsonl` untuk melihat entri yang belum diproses, kalimat yang belum terpetakan, dan keluaran yang gagal diperiksa. Gunakan `--full` untuk memeriksa penerima, durasi, dan pemicu efek pada sumber asli. Model bisa salah mengaitkan angka dengan efek meskipun angka tersebut ada di dalam teks.

| Berkas | Isi |
| --- | --- |
| `evidence.jsonl` | ID, judul, teks, posisi dalam deskripsi, dan URL sumber tiap potongan |
| `vectors.faiss` dan `row_ids.json` | Vektor dan pemetaan nomor baris ke ID bukti |
| `graph.json` | Simpul dan relasi beserta ID bukti pendukung |
| `manifest.json` | Versi data, konfigurasi model, jumlah entri yang diproses, dan sidik berkas |
