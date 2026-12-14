"""Generate synced SRT and styled ASS subtitles for BridgeEvo Demo Video."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
OUT_SRT = ROOT / "Videos" / "BridgeEvo_Demo_Final.srt"
OUT_ASS = (
    Path(r"C:\Users\Farhan\.gemini\antigravity\brain\a32e7d00-9b43-476e-a871-fe6c6dceac5c\scratch\demo_vid")
    / "demo_subs.ass"
)

# Synced directly against ffmpeg silencedetect + audio review of 2026-12-14 23-22-32.mp4 (346.72s)
CUES: list[tuple[float, float, str]] = [
    (2.90, 4.70, "Assalamu'alaikum warahmatullahi wabarakatuh."),
    (7.35, 13.30, "Halo, pada video ini saya akan mendemonstrasikan\nprototipe optimasi struktur jembatan rangka baja"),
    (13.45, 18.40, "berbasis Algoritma Evolusioner untuk studi kasus\npenyeberangan maritim bentang 320 meter."),
    (19.25, 25.10, "Masalah optimasi ini memiliki 543 variabel\nkeputusan campuran, diskret dan kontinu,"),
    (25.35, 33.25, "mencakup geometri dek, bentuk rangka atas-bawah,\ntopologi 414 kandidat batang, dan diameter pipa baja."),
    (33.70, 40.30, "Setiap desain dievaluasi menggunakan analisis elemen\nhingga (FEA) 2D dengan 4 kasus pembebanan statis,"),
    (40.80, 49.90, "dan harus memenuhi 12 kendala rekayasa:\ntegangan, tekuk Euler, lendutan maksimum 400 mm,"),
    (50.10, 55.85, "ruang bebas kapal, batas ketinggian datar 96 m,\nserta kelandaian jalan."),
    (56.20, 61.75, "Pada Generasi 0 yang tampil di layar, bentuk awalnya\nsengaja belum beraturan dan belum layak,"),
    (62.05, 66.75, "dengan total pelanggaran kendala V sebesar 14,35,"),
    (67.20, 74.95, "karena populasi awal 64 individu diinisialisasi acak\ntanpa menyuntikkan bentuk pelengkung sejak awal."),
    (76.10, 82.65, "Algoritma menggunakan pemeringkatan feasibility-first\ndari Deb yang bekerja dalam dua fase."),
    (82.95, 86.95, "Pada fase pertama, dari Generasi 0 hingga Generasi 57,"),
    (87.85, 90.95, "prioritasnya hanya menurunkan pelanggaran kendala sampai 0."),
    (91.20, 97.80, "Di Generasi 57, desain layak pertama ditemukan dengan\nmassa 6.813 ton dan 12/12 kendala terpenuhi."),
    (98.10, 105.65, "Terlihat algoritma secara alami membentuk ruang\npelengkung di atas alur pelayaran kapal."),
    (106.00, 110.45, "Masuk ke fase kedua, dari Generasi 57 hingga 250,"),
    (110.50, 116.70, "algoritma memangkas batang redundan dan mengecilkan\ndiameter pipa sambil menjaga semua kendala tetap aman."),
    (117.10, 124.75, "Hasil akhirnya di Generasi 250 mencapai massa 2.329,3 ton\ndengan 279 batang aktif,"),
    (125.15, 132.40, "atau turun 65,8% dibanding desain layak pertama."),
    (132.95, 139.35, "Di mode Utilization, warna batang menunjukkan rasio\ntegangan dan tekuk terhadap kapasitas izin,"),
    (139.60, 143.95, "sedangkan di mode Diameter terlihat\ndistribusi ketebalan pipa."),
    (144.20, 148.85, "Tampilan 3D ini membantu memvisualisasikan\ngeometri rangka secara utuh."),
    (150.45, 160.85, "Untuk memverifikasi hasilnya secara kuantitatif,\ngrafik konvergensi memperlihatkan transisi jelas"),
    (161.25, 167.00, "antara penurunan pelanggaran di awal dan penurunan massa\nsetelah Generasi 57."),
    (167.30, 173.85, "Pada grafik 12 kendala di sebelahnya, seluruh rasio\nberada di bawah garis batas 1,00"),
    (174.35, 178.40, "dengan rasio maksimum 0,990. Lendutan terbesar\ntercatat 382 mm dari batas 400 mm,"),
    (178.65, 183.40, "dan ruang bebas kapal terjaga di 23,47 meter."),
    (183.45, 189.25, "Sebagai uji keandalan, pengujian pada 5 random seed berbeda\nmenghasilkan tingkat kelayakan 5 dari 5,"),
    (189.55, 193.50, "dengan rata-rata massa 2.581,5 ton."),
    (194.30, 202.95, "Selanjutnya, untuk menguji adaptasi algoritma pada batas berbeda,\nkami menjalankan 3 skenario studi kasus batas datar."),
    (203.15, 208.35, "Pertama, Selat Laut sebagai skenario utama\nberakhir di massa 2.329,3 ton."),
    (209.10, 216.20, "Kedua, skenario tebing ke pelabuhan yang asimetris\n(32 ke 40 m) menghasilkan 2.180,0 ton."),
    (216.45, 222.20, "Ketiga, skenario ruang udara ketat +84 m\ndengan pasang badai +4,5 m"),
    (222.40, 228.10, "membutuhkan 131 generasi untuk mencapai layak\ndan berakhir di 2.873,5 ton,"),
    (228.15, 234.55, "lebih berat karena tinggi rangka sangat dibatasi."),
    (234.70, 241.20, "Di kartu bawah ditampilkan pula estimasi kasar biaya\ndan emisi karbon berbasis tonase sebagai pembanding."),
    (242.70, 250.30, "Untuk membuktikan performa ini berasal dari rancangan algoritma,\nkami membandingkan 5 algoritma dengan anggaran FEA setara,"),
    (250.35, 255.60, "yakni tepat 7.680 evaluasi FEA pada 5 random seed."),
    (255.80, 263.10, "Hasilnya, Random Search, Differential Evolution, dan PSO\ngagal mencapai satu pun desain layak (0 dari 5 seed),"),
    (263.40, 269.30, "karena sulit menangani 543 variabel campuran\ndan 12 kendala ketat sekaligus."),
    (269.35, 276.85, "Algoritma (1+λ)-ES berhasil pada 4 dari 5 seed,\ndan pada seed 2027 yang kita inspeksi"),
    (277.15, 283.50, "nyaris layak dengan lendutan 403,2 mm,\nsedikit melewati batas 400 mm."),
    (283.75, 290.10, "Sementara Structured GA dengan operator crossover dan mutasi\nkhusus rangka mencapai 5 dari 5 seed layak,"),
    (290.30, 293.60, "dan di layar ini kita dapat langsung membandingkan\nbentuk jembatan tiap algoritma."),
    (294.80, 299.25, "Selain memutar hasil prakomputasi,\nUI ini mendukung eksekusi langsung (Live GA)."),
    (299.70, 305.65, "Pengguna dapat mengubah parameter geometri, batas ketinggian,\nmaupun memilih salah satu dari 5 algoritma,"),
    (305.90, 312.80, "lalu memantau proses evolusinya secara real-time melalui\nServer-Sent Events dan menghentikannya kapan saja."),
    (313.35, 320.30, "Sebagai penutup, sistem ini menunjukkan bahwa Structured GA\ndengan pemeringkatan feasibility-first"),
    (320.35, 325.85, "mampu menghasilkan struktur rangka 320 m yang layak\ndan efisien secara konsisten di berbagai skenario kendala."),
    (326.40, 331.40, "Perlu dicatat bahwa ini adalah prototipe akademik\nmenggunakan model rangka 2D linier-elastis,"),
    (331.75, 335.65, "beban statis, dan tekuk Euler sederhana."),
    (336.05, 339.95, "Belum mencakup variabel luar seperti beban dinamis\nangin atau gempa,"),
    (340.35, 343.25, "dan skenario Selat Laut di sini bersifat konseptual."),
    (343.55, 346.20, "Terima kasih. Wassalamu'alaikum warahmatullahi wabarakatuh."),
]


def fmt_srt(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, rem = divmod(ms, 3600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def fmt_ass(sec: float) -> str:
    cs = int(round(sec * 100))
    h, rem = divmod(cs, 360_000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h:d}:{m:02d}:{s:02d}.{cs:02d}"


def main() -> None:
    OUT_SRT.parent.mkdir(parents=True, exist_ok=True)
    OUT_ASS.parent.mkdir(parents=True, exist_ok=True)

    srt_lines: list[str] = []
    for idx, (s, e, text) in enumerate(CUES, start=1):
        srt_lines.append(f"{idx}\n{fmt_srt(s)} --> {fmt_srt(e)}\n{text}\n")
    OUT_SRT.write_text("\n".join(srt_lines), encoding="utf-8")

    # BorderStyle=3 uses opaque/translucent box behind text; MarginR=370 avoids overlapping bottom-right PiP
    ass_header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,36,&H00FFFFFF,&H000000FF,&H7814171C,&H8814171C,-1,0,0,0,100,100,0,0,3,8,0,2,120,380,30,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ass_events: list[str] = []
    for s, e, text in CUES:
        ass_text = text.replace("\n", r"\N")
        ass_events.append(f"Dialogue: 0,{fmt_ass(s)},{fmt_ass(e)},Default,,0,0,0,,{ass_text}")

    OUT_ASS.write_text(ass_header + "\n".join(ass_events) + "\n", encoding="utf-8")
    print(f"Wrote {len(CUES)} subtitle cues to {OUT_SRT} and {OUT_ASS}")


if __name__ == "__main__":
    main()
