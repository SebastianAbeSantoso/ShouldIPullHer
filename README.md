# ShouldIPullHer

ShouldIPullHer adalah asisten percakapan untuk pemain *Silver Palace* yang ingin membandingkan karakter sebelum *pull*. Rekomendasi akan mempertimbangkan siapa yang sudah ada di tim dan kemampuan apa yang kamu cari.

Proyek ini masih dalam tahap perancangan. [Data awal](#data-karakter) mencakup 20 karakter.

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

ShouldIPullHer akan mengadaptasi **KG²RAG** dari [Zhu dkk. (2025)](https://aclanthology.org/2025.naacl-long.449/). Asisten akan memakai riwayat percakapan untuk memperjelas pertanyaan, mencari deskripsi kemampuan yang relevan, lalu menelusuri graf pengetahuan untuk melengkapi dan menyusun bukti sebelum model menjawab.

Pada pertanyaan terakhir, “efeknya” merujuk pada *Quenched State* milik Cinderella. Riwayat percakapan membantu asisten mengenali efek yang dimaksud. Graf akan menghubungkan dua deskripsi lewat nama efek itu.

- `cinderella.ultimate` menjelaskan cara mengaktifkan *Quenched State* dan durasi maksimalnya, yaitu 12 detik.
- `cinderella.ultimate.2` menjelaskan bahwa *Quenched State* berakhir saat *All to Ashes* selesai.

Jika pencarian hanya menemukan deskripsi pertama, asisten tahu berapa lama efeknya bisa bertahan. Untuk menjawab apakah menekan *Ultimate* lagi akan mempersingkat durasinya, asisten juga perlu membaca deskripsi kedua.

## Teknologi dan dasar metode

| Tahap | Peran dalam ShouldIPullHer | Rujukan |
| --- | --- | --- |
| Representasi teks | [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) akan mengubah pertanyaan dan deskripsi kemampuan menjadi vektor 384 dimensi. Model akan dijalankan di CPU dengan ONNX Runtime. | [Reimers dan Gurevych (2019), *Sentence-BERT*](https://aclanthology.org/D19-1410/) |
| Pencarian semantik | FAISS akan memilih tiga deskripsi dengan kemiripan kosinus tertinggi. Indeks `IndexFlatIP` menghitung hasil kali dalam setelah vektor pertanyaan dan deskripsi dinormalisasi ke panjang satu. | [Douze dkk. (2024), *The Faiss library*, Tabel 2](https://arxiv.org/pdf/2401.08281#page=4) |
| Penelusuran graf | NetworkX akan menyimpan hubungan antara karakter, kemampuan, efek, dan penerima efek. Dari hasil awal FAISS, asisten akan menelusuri hubungan ini untuk menemukan deskripsi terkait. | [Zhu dkk. (2025), *Knowledge Graph-Guided Retrieval Augmented Generation*](https://aclanthology.org/2025.naacl-long.449/) |
| Rekomendasi | Asisten akan menyaring karakter berdasarkan syarat wajib pemain, lalu membandingkan pilihan yang tersisa sesuai preferensinya. Jika pemain mencari bonus untuk tim, bonus yang hanya berlaku bagi pemilik kemampuan tidak memenuhi syarat. | [Felfernig dan Burke (2008)](https://doi.org/10.1145/1409540.1409544) dan [Uta dkk. (2024), bagian 3.3](https://doi.org/10.3389/fdata.2024.1304439) |
| Penyusunan jawaban | Model bahasa akan menerima pertanyaan beserta deskripsi terpilih dan mengutip ID sumber untuk mendukung jawabannya. | [Lewis dkk. (2020), *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks*](https://arxiv.org/abs/2005.11401) |
| Evaluasi | RAGAS akan mengukur relevansi konteks, kesesuaian jawaban dengan bukti, dan relevansi jawaban terhadap pertanyaan. | [Es dkk. (2024), *RAGAs*](https://aclanthology.org/2024.eacl-demo.16/) |

### Apa yang akan diuji?

Apakah penelusuran graf membantu asisten menemukan kedua deskripsi yang diperlukan untuk menjawab pertanyaan tentang Cinderella?

- **RAG dengan FAISS** akan langsung meneruskan tiga hasil teratas ke model bahasa.
- **RAG dengan FAISS dan graf** akan memulai pencarian dari tiga hasil yang sama, menambahkan deskripsi terkait melalui graf, menghapus duplikat, lalu memilih kembali paling banyak tiga deskripsi untuk model.

Kedua metode akan memakai pertanyaan, data, model bahasa, dan penilai yang sama. Untuk contoh Cinderella, pengujian juga akan memeriksa apakah konteks akhir memuat kedua ID sumber yang dibutuhkan.

Versi pertama belum mencakup simulasi rotasi, perhitungan *damage* akhir, atau peluang memperoleh karakter.

## Data karakter

Data diambil dari [Silver Palace Database](https://silverpalace.life/database/skills/) pada 16 Desember 2026. Profil dan daftar kemampuan tiap karakter tersedia di [`characters.json`](https://github.com/SebastianAbeSantoso/ShouldIPullHer/blob/6016633f9416ba0b83c372b75b1f7542a68ab2cb/data/characters.json). Untuk memeriksa kutipan, cari ID seperti `[cinderella.ultimate]` di [`characters.txt`](https://github.com/SebastianAbeSantoso/ShouldIPullHer/blob/6016633f9416ba0b83c372b75b1f7542a68ab2cb/data/characters.txt).
