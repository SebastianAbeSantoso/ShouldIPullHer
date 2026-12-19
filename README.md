# ShouldIPullHer

ShouldIPullHer adalah asisten percakapan untuk pemain *Silver Palace* yang ingin membandingkan karakter sebelum *pull*. Rekomendasi akan mempertimbangkan siapa yang sudah ada di tim dan kemampuan apa yang kamu cari.

Pengambilan dan validasi [data karakter](#data-karakter) sudah berjalan. Percakapan di bawah merupakan contoh rancangan. Pencarian, percakapan dan evaluasi RAGAS belum tersedia.

## Menyiapkan data

Jalankan dari direktori utama dengan Python 3.12 dan PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py verify --snapshot 2026-12-19
```

Perintah `verify` memeriksa berkas lokal, jumlah entri, ID dan hubungan antarkatalog tanpa mengakses situs. Untuk mengambil data terbaru, jalankan `python main.py fetch`. Program memakai tanggal lokal sebagai nama versi dan menyimpan halaman di `refresh/<tanggal>/`. Jika unduhan terputus, ulangi perintah pada hari yang sama untuk melanjutkan.

Untuk mengolah ulang halaman yang sudah tersimpan, jalankan `python main.py fetch --offline --snapshot 2026-12-19` dengan tanggal yang sesuai. Program menolak menimpa versi yang isinya berbeda. Jalankan `python -m unittest discover -s tests -v` untuk menguji pengolahan data.

## Contoh percakapan

> **Pemain**<br>
> Aku sudah punya Cordelia. Masih perlu *pull* Cinderella?
>
> **ShouldIPullHer**<br>
> Apa yang kamu cari dari Cinderella?
>
> **Pemain**<br>
> Kalau aku fokus menyerang satu musuh, aku mau musuh lain tetap kena *damage*.
>
> **ShouldIPullHer**<br>
> Untuk gaya main itu, Cinderella layak kamu *pull*. *Ultimate* Cordelia menghasilkan *damage* Ignis dan memberi 80 *Chainsaw Speed*. Cinderella punya *Carriage of Conflagration* yang mengaktifkan *Quenched State* hingga 12 detik. Selama itu, semua musuh terkena *damage* Ignis setiap detik.
>
> **Pemain**<br>
> Kalau aku langsung tekan *Ultimate* lagi, efeknya tetap jalan?
>
> **ShouldIPullHer**<br>
> Kalau kamu menekan *Ultimate* lagi, Cinderella akan memakai *All to Ashes*. Begitu serangan itu selesai, *Quenched State* ikut berakhir. Kalau mau 12 detik penuh, cukup tekan *Ultimate* sekali. *All to Ashes* akan aktif otomatis saat durasinya habis.
>
> Sumber · [`cordelia.ultimate`](https://github.com/SebastianAbeSantoso/ShouldIPullHer/blob/6016633f9416ba0b83c372b75b1f7542a68ab2cb/data/characters.txt#L658-L659) · [`cinderella.ultimate`](https://github.com/SebastianAbeSantoso/ShouldIPullHer/blob/6016633f9416ba0b83c372b75b1f7542a68ab2cb/data/characters.txt#L166-L167) · [`cinderella.ultimate.2`](https://github.com/SebastianAbeSantoso/ShouldIPullHer/blob/6016633f9416ba0b83c372b75b1f7542a68ab2cb/data/characters.txt#L169-L170)

## Rancangan sistem

ShouldIPullHer akan memakai **GraphRAG dengan penelusuran yang diarahkan model bahasa**. Pencarian semantik menemukan deskripsi awal. Graf menghubungkan karakter, kemampuan, Psyche, Motive dan efeknya. Model perencana memilih hubungan yang perlu diperiksa sebelum asisten menyusun jawaban.

Misalnya, pemain bertanya siapa yang bisa memperkuat serangan Ignis Cinderella. Deskripsi Ultimate Cinderella menjelaskan jenis kerusakannya. Pasif Red Rose menjelaskan bonus Ignis untuk seluruh tim saat ledakan *Rose Bloom* mengenai musuh. Kedua deskripsi mendukung rekomendasi itu. Karakter lain yang sekadar menghasilkan kerusakan Ignis belum tentu memberi bonus kepada Cinderella.

```mermaid
flowchart TD
    Q["Pertanyaan dan riwayat"] --> S["Perjelas rujukan dan tujuan"]
    S -->|Ambigu| C["Minta klarifikasi"]
    S -->|Jelas| R["FAISS dan pencarian nama"]
    R --> P["Perencana memilih tindakan"]
    P -->|expand| G["Telusuri relasi di NetworkX"]
    P -->|next_batch| N["Buka kandidat berikutnya"]
    G --> P
    N --> P
    P -->|stop atau batas tercapai| E["Pilih bukti sesuai anggaran"]
    E --> A["Susun jawaban dan periksa kutipan"]
```

### Cara kerja penelusuran

1. Aplikasi menyimpan informasi yang diberikan pemain selama sesi. Jika pemain menyebut Rex P2, asisten mengetahui tingkat Psyche Rex. Untuk menjelaskan efeknya, asisten tetap perlu membaca sumber.
2. MiniLM mengubah kueri dan teks menjadi vektor 384 dimensi. Setelah normalisasi, FAISS `IndexFlatIP` mengurutkan sepuluh kandidat menurut kemiripan kosinus. Perencana menerima lima kandidat pertama dan ID entitas yang dikenali.
3. Perencana dapat meminta `expand` untuk mengikuti relasi, `next_batch` untuk membuka sisa peringkat, atau `stop` untuk mengakhiri pencarian. Python memeriksa ID dan relasi, menjalankan tindakan, lalu mengirim hasilnya ke perencana. Batas awalnya lima keputusan.
4. Program menggabungkan ID yang sama dan memilih bukti yang melengkapi fakta yang dibutuhkan. Anggaran awal **2.048 token** mencakup teks dan ID sumber. Jika bukti kurang, asisten menjelaskan batas jawabannya.

Jumlah kandidat, batas putaran dan anggaran token akan diuji pada soal pengembangan. Versi pertama belum mencakup simulasi rotasi, perhitungan kerusakan akhir atau peluang memperoleh karakter.

### Model yang direncanakan

| Peran | Model | Tugas |
| --- | --- | --- |
| Representasi teks | [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | Membentuk vektor di CPU melalui ONNX Runtime. |
| Perencana | [Gemma 3 4B IT](https://huggingface.co/google/gemma-3-4b-it) | Memilih tindakan yang tersedia berdasarkan hasil pencarian. |
| Pembangkit jawaban | [Nanbeige4.3-3B](https://huggingface.co/Nanbeige/Nanbeige4.3-3B-GGUF) | Menjawab pertanyaan pemain dengan kutipan. |
| Penilai | [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B) | Menilai hasil tersimpan melalui RAGAS. |

## Teknologi dan dasar metode

Pengolahan data sudah berjalan. Tahap lain di tabel ini masih berupa rancangan.

| Tahap | Penerapan dalam ShouldIPullHer | Rujukan |
| --- | --- | --- |
| Pengolahan data | Pydantic memeriksa setiap entri. pandas memeriksa ID ganda, hubungan pemilik dan kelengkapan katalog. | [McKinney (2010)](https://proceedings.scipy.org/articles/proceedings-2010.pdf#page=63) |
| Ekstraksi relasi | Kenali pemicu, penerima dan durasi efek dari pola frasa. Simpan teks sumber setiap relasi. | [Valenzuela-Escárcega dkk. (2020)](https://aclanthology.org/2020.lrec-1.267/) |
| Percakapan | Perbarui keadaan sesi, ubah pertanyaan lanjutan menjadi kueri mandiri dan klarifikasi rujukan ambigu. | [Hu dkk. (2022)](https://aclanthology.org/2022.findings-emnlp.193/), [Elgohary dkk. (2019)](https://aclanthology.org/D19-1605/), [J. Xu dkk. (2019)](https://aclanthology.org/D19-1172/) |
| Pencarian | Cocokkan nama dan alias dengan ID, lalu gunakan kemiripan vektor untuk mencari deskripsi terkait. | [Hebert dkk. (2022)](https://aclanthology.org/2022.wnut-1.8/), [Reimers dan Gurevych (2019)](https://aclanthology.org/D19-1410/), [Douze dkk. (2024)](https://arxiv.org/abs/2401.08281) |
| Perluasan graf | Hubungkan hasil awal dengan bukti lain melalui entitas dan relasi. | [KG²RAG](https://aclanthology.org/2025.naacl-long.449/) |
| Keputusan perencana | Pilih satu tindakan, amati hasil dan tentukan apakah bukti sudah cukup. | [Think-on-Graph](https://arxiv.org/abs/2307.07697), [ReAct](https://arxiv.org/abs/2210.03629) |
| Pemilihan bukti | Utamakan cakupan fakta, kurangi pengulangan dan perhitungkan token tambahan. | [Lin dan Bilmes (2010)](https://aclanthology.org/N10-1134/), [Carbonell dan Goldstein (1998)](https://www.cs.cmu.edu/afs/cs/Web/People/jgc/publication/MMR_DiversityBased_Reranking_SIGIR_1998.pdf), [S. Xu dkk. (2026)](https://aclanthology.org/2026.findings-acl.1052/) |
| Rekomendasi | Saring syarat wajib, misalnya Motive bintang empat untuk kelas Hero, lalu pertimbangkan tujuan pemain. | [Felfernig dan Burke (2008)](https://doi.org/10.1145/1409540.1409544), [Uta dkk. (2024)](https://doi.org/10.3389/fdata.2024.1304439) |
| Jawaban dan kutipan | Sertakan teks sumber bersama pertanyaan dan periksa dukungan untuk klaim mekanik. | [Lewis dkk. (2020)](https://arxiv.org/abs/2005.11401), [Gao dkk. (2023)](https://aclanthology.org/2023.emnlp-main.398/) |
| Evaluasi | Nilai jawaban melalui RAGAS dan periksa sampel secara manual. | [Es dkk. (2024)](https://aclanthology.org/2024.eacl-demo.16/), [Saad-Falcon dkk. (2024)](https://aclanthology.org/2024.naacl-long.20/) |

Proyek ini mengadaptasi perluasan bukti dari KG²RAG dan pemilihan jalur dari Think-on-Graph. Perencana memilih satu tindakan per putaran. Penyusunan konteks memakai cakupan fakta dan biaya token. Algoritma pohon rentang maksimum KG²RAG, pencarian paralel beberapa jalur pada Think-on-Graph, dan rumus MMR lengkap berada di luar rancangan ini.

## Evaluasi

RAGAS akan mengukur relevansi konteks, dukungan bukti terhadap jawaban (*faithfulness*) dan relevansi jawaban. Hasil akan dirangkum per kategori soal, disertai jumlah skor valid dan kegagalan. Klarifikasi dan penolakan akan diperiksa terpisah.

Untuk contoh *Quenched State*, pemeriksa perlu memastikan bahwa sumber menjelaskan kapan serangan kedua dipicu dan kapan status berakhir. Untuk rekomendasi tim, pemeriksa juga perlu memastikan bahwa bonus berlaku bagi karakter yang dituju. ID yang valid saja belum membuktikan bahwa isi kutipan mendukung klaim.

## Data karakter

Versi [19 Desember 2026](data/2026-12-19/) memuat empat katalog dari SilverPalace.life. Setiap baris JSONL menyimpan satu entri beserta ID dan tautan sumber.

| Katalog | Entri | Isi |
| --- | ---: | --- |
| [Karakter](data/2026-12-19/characters.jsonl) | 20 | Profil, kelas, elemen dan kelangkaan |
| [Kemampuan](data/2026-12-19/skills.jsonl) | 100 | Jenis, nama dan deskripsi utuh |
| [Psyche](data/2026-12-19/psyche.jsonl) | 120 | Enam simpul per karakter beserta efeknya |
| [Motive](data/2026-12-19/motives.jsonl) | 71 | Kelas, kelangkaan, statistik dan efek untuk lima tingkat Attunement |

Contoh percakapan masih merujuk ke [potongan teks 16 Desember](https://github.com/SebastianAbeSantoso/ShouldIPullHer/blob/6016633f9416ba0b83c372b75b1f7542a68ab2cb/data/characters.txt). Pada data baru, kedua potongan Ultimate Cinderella berada dalam satu entri `cinderella.ultimate`.
