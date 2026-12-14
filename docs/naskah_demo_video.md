# Naskah & Struktur Video Demo — BridgeEvo Studio (Bahasa Indonesia)

> **Konteks:** Presentasi proyek kuliah / akademik (nada lugas, teknis, objektif, serta transparan terhadap batasan prototipe 2D).

---

## Persiapan Singkat Sebelum Rekam

1. Jalankan server GUI dari folder `outputs/`:
   ```powershell
   python -m bridge_evo_gui --host 127.0.0.1 --port 8080
   ```
2. Buka `http://127.0.0.1:8080` di browser dengan layar penuh (`1920×1080` atau `1280×720`), aktifkan toggle narasi **`ID`** di pojok kanan atas jika ingin teks deskripsi berbahasa Indonesia.
3. Rekam layar + suara (misalnya lewat OBS Studio atau Clipchamp). Kecepatan bicara santai (~130 kata/menit) cocok untuk durasi **±4 menit**.

---

## Struktur & Naskah Video Demo (±4 Menit)

### Bagian 1 — Pembukaan & Perumusan Masalah (`0:00 – 0:45`)
* **Aksi di layar:**
  * Tampilkan halaman utama `BridgeEvo Studio` dengan studi kasus **Selat Laut Maritime Crossing** pada **Gen 0** (tampilan 2D).
  * Arahkan kursor sekilas ke zona navigasi kapal (kotak bawah), garis batas ketinggian datar **`+96 m`**, dan kartu metrik KPI.
* **Narasi:**
  > "Halo, pada video ini saya akan mendemonstrasikan prototipe optimasi struktur jembatan rangka baja berbasis algoritma evolusioner untuk studi kasus penyeberangan maritim bentang 320 meter.
  >
  > Masalah optimasi ini memiliki 543 variabel keputusan campuran—diskret dan kontinu—yang mencakup geometri dek, bentuk rangka atas-bawah, topologi 414 kandidat batang, serta diameter pipa baja. Setiap desain dievaluasi menggunakan analisis elemen hingga (FEA) 2D dengan 4 kasus pembebanan statis dan harus memenuhi 12 kendala rekayasa: tegangan, tekuk Euler, lendutan maksimum 400 milimeter, ruang bebas kapal, batas ketinggian datar +96 meter, serta kelandaian jalan.
  >
  > Pada Generasi 0 yang tampil di layar, bentuk awalnya sengaja dibuat tidak beraturan dan belum layak—dengan total pelanggaran kendala $V = 14,35$—karena populasi awal 64 individu diinisialisasi secara acak tanpa menyuntikkan bentuk pelengkung sejak awal."

---

### Bagian 2 — Proses Evolusi 2 Fase & Inspeksi 2D/3D (`0:45 – 1:45`)
* **Aksi di layar:**
  * Tekan **Play** (atau geser slider) dari **Gen 0 → Gen 57** (jeda sebentar saat status berubah menjadi *Feasible*) → lanjut ke **Gen 250**.
  * Ganti mode tampilan dari `Structure` ke **`Utilization`** dan **`Diameter`**, lalu klik **`3D`** (dan putar kamera sebentar).
* **Narasi:**
  > "Algoritma menggunakan pemeringkatan *feasibility-first* dari Deb yang bekerja dalam dua fase.
  >
  > Pada Fase 1, dari Generasi 0 hingga Generasi 57, prioritasnya hanya menurunkan pelanggaran kendala sampai nol. Di Generasi 57, desain layak pertama ditemukan dengan massa 6.813 ton dan 12 dari 12 kendala terpenuhi—terlihat bahwa algoritma secara alami membentuk ruang pelengkung di atas alur pelayaran kapal.
  >
  > Masuk ke Fase 2, dari Generasi 57 hingga 250, algoritma memangkas batang yang tidak diperlukan dan mengecilkan diameter pipa sambil menjaga semua kendala tetap aman. Hasil akhirnya di Generasi 250 mencapai massa 2.329,3 ton dengan 279 batang aktif—atau turun 65,8 persen dibanding desain layak pertama.
  >
  > Di mode *Utilization*, warna batang menunjukkan rasio tegangan dan tekuk terhadap kapasitas izin, sedangkan di mode *Diameter* terlihat distribusi ketebalan pipa. Tampilan 3D ini membantu memvisualisasikan geometri rangka secara utuh."

---

### Bagian 3 — Grafik Konvergensi & Verifikasi 12 Kendala (`1:45 – 2:15`)
* **Aksi di layar:**
  * Gulir ke panel grafik **Convergence History** dan **12 Engineering Constraints**.
  * Sorot batas garis `1,00` pada grafik kendala, serta angka lendutan (`382,0 mm <= 400 mm`) dan ruang bebas kapal (`23,47 m`, margin `+1,47 m`).
* **Narasi:**
  > "Untuk memverifikasi hasilnya secara kuantitatif, grafik konvergensi memperlihatkan transisi jelas antara penurunan pelanggaran di awal dan penurunan massa setelah Generasi 57.
  >
  > Pada grafik 12 kendala di sebelahnya, seluruh rasio berada di bawah garis batas 1,00, dengan rasio maksimum 0,990. Lendutan terbesar tercatat 382 milimeter dari batas 400 milimeter, dan ruang bebas kapal terjaga di 23,47 meter. Sebagai uji keandalan, pengujian pada 5 *random seed* berbeda menghasilkan tingkat kelayakan 5 dari 5, dengan rata-rata massa 2.581,5 ton."

---

### Bagian 4 — Perbandingan 3 Studi Kasus (`2:15 – 2:45`)
* **Aksi di layar:**
  * Buka tab **`Compare` → `Bridge designs`**.
  * Tunjukkan ketiga jembatan dalam skala yang sama: **Selat Laut (`+96 m`)**, **Asymmetric Cliff-to-Port (`+100 m`)**, dan **Tight-Airspace & Storm-Surge (`+84 m`)**.
* **Narasi:**
  > "Selanjutnya, untuk menguji adaptasi algoritma terhadap kondisi batas yang berbeda, kami menjalankan tiga skenario studi kasus dengan garis batas ketinggian datar.
  >
  > Pertama, Selat Laut sebagai skenario utama berakhir di 2.329,3 ton. Kedua, skenario tebing-ke-pelabuhan yang asimetris dari elevasi 32 ke 40 meter menghasilkan 2.180,0 ton. Ketiga, skenario ruang udara ketat +84 meter dengan pasang badai +4,5 meter membutuhkan 131 generasi untuk mencapai desain layak dan berakhir di 2.873,5 ton—lebih berat karena tinggi rangka sangat dibatasi. Di kartu bawah juga ditampilkan estimasi kasar biaya dan emisi karbon berbasis tonase baja sebagai konteks perbandingan."

---

### Bagian 5 — Benchmark 5 Algoritma (`2:45 – 3:25`)
* **Aksi di layar:**
  * Klik sub-tab **`Compare` → `Algorithms`**.
  * Tunjukkan tabel benchmark 5 *seed* (anggaran setara `7.680` evaluasi FEA per *seed*) dan galeri 5 bentuk jembatan Seed 2027 di bawahnya.
  * Klik **`Inspect bridge`** pada **`Random Search`** atau **`PSO`**, lalu pindah ke **`(1+λ)-ES`** dan **`Structured GA`** lewat bar pemilihan algoritma di panggung utama.
* **Narasi:**
  > "Untuk membuktikan apakah performa ini memang berasal dari rancangan algoritma, kami membandingkan 5 algoritma dengan anggaran evaluasi FEA yang sama persis, yaitu 7.680 evaluasi pada 5 *seed*.
  >
  > Hasilnya, *Random Search*, *Differential Evolution*, dan *PSO* semuanya gagal mencapai satu pun desain layak, yakni 0 dari 5 *seed*, karena sulit menangani 543 variabel diskret-kontinu dan 12 kendala ketat secara bersamaan.
  >
  > Algoritma *(1+λ)-ES* berhasil pada 4 dari 5 *seed*, dan pada Seed 2027 yang kita inspeksi ini nyaris layak dengan lendutan 403,2 milimeter—sedikit melewati batas 400 milimeter. Sementara itu, *Structured GA* dengan operator *crossover* dan mutasi khusus rangka mencapai 5 dari 5 *seed* layak, dan di layar ini kita bisa langsung membandingkan bentuk jembatan tiap algoritma."

---

### Bagian 6 — Demo Eksekusi Langsung (`Live GA`) (`3:25 – 3:45`)
* **Aksi di layar:**
  * Pindah ke tab **`Live GA`**.
  * Tunjukkan parameter skenario yang dapat diubah dan dropdown **`Algorithm`** (berisi 5 algoritma).
  * Jalankan run singkat (misalnya `Pop = 24`, `Gen = 40`, `Structured GA`), biarkan grafik & jembatan bergerak beberapa detik via *streaming* SSE, lalu klik **`Cancel Run`** untuk menunjukkan kontrol eksekusi.
* **Narasi:**
  > "Selain memutar hasil pra-komputasi, antarmuka ini mendukung eksekusi langsung. Pengguna dapat mengubah parameter geometri, batas ketinggian, maupun memilih salah satu dari 5 algoritma, lalu memantau proses evolusinya secara *real-time* melalui *Server-Sent Events* dan menghentikannya kapan saja."

---

### Bagian 7 — Kesimpulan & Batasan Akademik (`3:45 – 4:05`)
* **Aksi di layar:**
  * Kembali ke desain akhir **Selat Laut Gen 250** (tampilan 2D atau 3D).
* **Narasi:**
  > "Sebagai penutup, sistem ini menunjukkan bahwa *Structured GA* dengan pemeringkatan *feasibility-first* mampu menghasilkan struktur rangka 320 meter yang layak dan efisien secara konsisten di berbagai skenario kendala.
  >
  > Perlu dicatat bahwa ini adalah prototipe akademik: analisisnya menggunakan model rangka 2D linier-elastis dengan beban statis dan tekuk Euler sederhana—belum mencakup beban dinamik angin atau gempa 3D, dan skenario Selat Laut di sini hanya prototipe inspirasi, bukan desain rekayasa detail. Terima kasih."

---

## Opsi Versi Ringkas (±2 Menit — Jika Waktu Presentasi Kelas Terbatas)

1. **`0:00 – 0:25`**: Masalah & Gen 0 (320 m, 543 gen, 12 kendala, populasi awal acak).
2. **`0:25 – 1:00`**: Putar evolusi Selat Laut `Gen 0 -> Gen 57 -> Gen 250` (`2.329,3 t`, `-65,8%`), tunjukkan mode `Utilization` + grafik 12 kendala (`<= 1,00`).
3. **`1:00 – 1:35`**: Tab `Compare -> Bridge designs` (3 skenario) lalu `Compare -> Algorithms` (5 algoritma: `Structured GA` 5/5 vs `ES` 4/5 vs `PSO/DE/Random` 0/5; klik 1 contoh `Inspect bridge`).
4. **`1:35 – 2:00`**: Jalankan `Live GA` singkat 10 detik + penutup & disclaimer prototipe 2D akademik.
