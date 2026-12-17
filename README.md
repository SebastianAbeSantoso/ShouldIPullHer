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

## Cara kerja

Pada pertanyaan terakhir, pemain hanya menyebut “efeknya”. Asisten akan menggunakan riwayat percakapan untuk mengaitkan kata itu dengan *Quenched State* milik Cinderella.

Dalam alur *retrieval-augmented generation* (RAG), sistem mencari deskripsi kemampuan sebelum model menyusun jawaban. Untuk menjawab pertanyaan tadi, model perlu membaca dua bagian. `cinderella.ultimate` memuat durasi 12 detik dan `cinderella.ultimate.2` menjelaskan syarat yang bisa mengakhirinya lebih awal. Pemain bisa memeriksa keduanya lewat tautan sumber di bawah jawaban.

Versi pertama belum mencakup simulasi rotasi, perhitungan *damage* akhir, atau peluang memperoleh karakter.

## Data karakter

Data diambil dari [Silver Palace Database](https://silverpalace.life/database/skills/) pada 16 Desember 2026. Profil dan daftar kemampuan tiap karakter tersedia di [`characters.json`](data/characters.json). Untuk memeriksa kutipan, cari ID seperti `[cinderella.ultimate]` di [`characters.txt`](data/characters.txt).
