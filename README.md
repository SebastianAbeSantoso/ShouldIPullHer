# ShouldIPullHer

Tanya jawab tentang karakter Silver Palace menggunakan RAG. MiniLM dan FAISS mencari tiga potongan teks yang paling dekat dengan pertanyaan. Qwen4-35B-A3B menerima pertanyaan dan ketiga potongan tersebut melalui NVIDIA NIM, lalu menjawab dalam bahasa Inggris.

## Menjalankan program

Gunakan Python 3.12 dan buka PowerShell di folder proyek. Buat virtual environment dan instal dependensi.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Salin `.env.example` menjadi `.env` jika belum ada. Isi nilai `NVIDIA_API_KEY` di dalamnya. Kalau ingin menjalankan program tanpa menyimpan kunci, masukkan kunci saat diminta di terminal.

```powershell
python SilverPalace.py
```

Saat pertama kali dijalankan, program mengunduh MiniLM dan tokenizer ke folder `models/`. Pembuatan indeks dan pencarian berjalan di CPU. Koneksi internet tetap diperlukan untuk mengakses NVIDIA NIM.

Coba masukkan pertanyaan berikut.

> What triggers Occam's Razor for the Detective and how long does its ATK bonus last?

`Top-3` menampilkan ketiga potongan yang ditemukan FAISS. `Sumber` hanya menampilkan ID yang dikutip dalam jawaban. Untuk membaca teks aslinya, cari ID tersebut di `data/characters.txt`. Jika informasi yang ditemukan kurang, model diminta menjawab “I don't know”. Ketik `exit` untuk keluar.

## Pengujian dan evaluasi

```powershell
python SilverPalace.py --batch
python SilverPalace.py --evaluate
```

`--batch` menjalankan 10 pertanyaan dari `questions.json` dan menyimpan jawaban beserta konteksnya di `results/responses.jsonl`. Jika folder `results/` sudah ada, program mengganti namanya menjadi `results-YYYYMMDD-HHMMSS/` sebelum memulai pengujian baru.

`--evaluate` menggunakan jawaban yang sudah tersimpan. RAGAS memakai Nemotron 3 Ultra melalui NVIDIA NIM untuk menilai *faithfulness*, *answer relevancy*, dan *context relevance*. Program juga menghitung Recall@3 berdasarkan ID sumber acuan. Skor tiap pertanyaan tersedia di `results/evaluation.csv` dan keluaran model penilai di `results/judge.jsonl`.

## Memperbarui data karakter

Folder `data/` sudah berisi data 20 karakter dari [Silver Palace Database](https://silverpalace.life/database/skills/). Jalankan perintah berikut hanya jika ingin memperbarui data.

```powershell
python scrape.py
```

Skrip menulis ulang `data/characters.json` dan `data/characters.txt`. Halaman yang sudah diunduh pada hari yang sama dibaca dari `refresh/`. Untuk mengunduh ulang pada hari yang sama, gunakan `--cache` dengan folder kosong.

Jika isi potongan teks berubah, periksa kembali ID acuan di `questions.json` dan jalankan `--batch` sebelum mengevaluasi ulang.
