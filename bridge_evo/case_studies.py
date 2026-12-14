"""Curated three-scenario Case Study suite for bridge_evo."""

from __future__ import annotations

from .config import SiteScenario


CASE_STUDIES: dict[str, SiteScenario] = {
    "pulau_laut_crossing": SiteScenario(
        key="pulau_laut_crossing",
        title="Selat Laut Maritime Crossing",
        subtitle="Pulau Laut Corridor Prototype (Flagship)",
        location_tag="Tanah Bumbu – Pulau Laut, South Kalimantan (Conceptual Prototype)",
        is_flagship=True,
        entry=30.0,
        exit=30.0,
        high_water=3.0,
        ship_height=20.0,
        ship_margin=2.0,
        channel=(110.0, 230.0),
        ceiling_offset=0.0,
        road_crown_min=5.0,
        narrative_en=(
            "Inspired by the planned Tanah Bumbu (Batulicin) to Pulau Laut (Kotabaru) "
            "maritime strait crossing in South Kalimantan, this flagship scenario models "
            "a 320 m single-span crossing linking equal 30 m coastal approaches over a "
            "120 m wide shipping channel (HHWL +3.0 m, 20 m vessel air draft + 2 m safety "
            "buffer = +25.0 m clearance envelope). Because a flat 30 m deck with a >= 6 m "
            "lower truss collides with the channel (+24 m < +25 m), the GA must evolve an "
            "upward road crown (>= +5.0 m), upper arch profile, and light tubular sizing "
            "from a neutral, infeasible boxy start."
        ),
        narrative_id=(
            "Terinspirasi oleh koridor rencana Jembatan Selat Laut (Tanah Bumbu – Pulau Laut, "
            "Kalimantan Selatan), studi kasus utama ini memodelkan bentang tunggal 320 m yang "
            "menghubungkan ujung jalan simetris +30 m di atas alur pelayaran selebar 120 m "
            "(HHWL +3,0 m, tinggi kapal 20 m + buffer 2 m = batas bebas +25,0 m). Karena dek "
            "datar 30 m dengan rangka bawah minimal 6 m pasti menabrak kanal (+24 m < +25 m), "
            "Algoritma Genetika harus menemukan sendiri lengkung jalan ke atas (>= +5,0 m), "
            "profil busur atas, dan efisiensi penampang pipa dari populasi awal kotak netral."
        ),
        disclaimer_en=(
            "Academic 2D prototype only: the actual Pulau Laut Strait Bridge project is "
            "planned as a multi-span cable-stayed bridge (350 m main span, 30 m KKJTJ "
            "navigational clearance). This model uses illustrative loads, 10 tubular steel "
            "sections, and 2D pin-jointed linear FEA to demonstrate evolutionary structural "
            "optimization rather than certified bridge design."
        ),
        disclaimer_id=(
            "Catatan prototipe akademik: proyek aktual Jembatan Pulau Laut direncanakan sebagai "
            "jembatan cable-stayed bentang utama 350 m dengan clearance KKJTJ 30 m. Model 2D "
            "rangka baja sendi-elastis linier ini bersifat konseptual/ilustratif untuk "
            "menunjukkan optimasi evolusioner dan bukan desain konstruksi tersertifikasi."
        ),
    ),
    "asymmetric_port_cliff": SiteScenario(
        key="asymmetric_port_cliff",
        title="Asymmetric Cliff-to-Port Crossing",
        subtitle="Uneven Bank Elevations & Deeper Cargo Channel",
        location_tag="Industrial Port Quay to Coastal Bluff (Comparative Case 2)",
        is_flagship=False,
        entry=32.0,
        exit=40.0,
        high_water=3.0,
        ship_height=24.0,
        ship_margin=2.0,
        channel=(110.0, 230.0),
        ceiling_offset=4.0,
        road_crown_min=3.0,
        narrative_en=(
            "Links a low +32 m port quay to an elevated +40 m coastal bluff (2.5% baseline "
            "approach gradient) across a deeper 24 m + 2 m cargo shipping lane (+29.0 m "
            "clearance roof). Breaking symmetry forces the optimizer to discover an asymmetric "
            "road camber (>= +3.0 m above chord) while capping peak roadway grade at 6.5% "
            "and redistributing axial stiffness toward the taller cliff abutment."
        ),
        narrative_id=(
            "Menghubungkan dermaga pelabuhan (+32 m) menuju tebing pantai (+40 m) dengan "
            "kemiringan dasar 2,5% melintasi alur kapal kargo yang lebih tinggi (24 m + 2 m "
            "buffer = batas +29,0 m). Ketidaksimetrisan elevasi ini menuntut algoritma "
            "membentuk profil lengkung jalan asimetris (>= +3,0 m di atas garis lurus ujung), "
            "menjaga gradien maksimum <= 6,5%, serta menyeimbangkan kekakuan rangka ke sisi tebing."
        ),
        disclaimer_en=(
            "Academic comparative scenario illustrating asymmetric abutment elevations and "
            "deeper vessel clearance under identical 2D linear truss FEA assumptions."
        ),
        disclaimer_id=(
            "Skenario komparatif akademik untuk menguji optimasi pada elevasi tumpuan tidak "
            "simetris dan alur kapal lebih tinggi di bawah asumsi FEA 2D linier yang sama."
        ),
    ),
    "airport_storm_surge": SiteScenario(
        key="airport_storm_surge",
        title="Tight-Airspace & Storm-Surge Estuary",
        subtitle="Climate Surge Below + Aviation Ceiling Above",
        location_tag="Coastal Airport Glide-Path & Surge Corridor (Comparative Case 3)",
        is_flagship=False,
        entry=30.0,
        exit=30.0,
        high_water=4.5,
        ship_height=20.0,
        ship_margin=2.0,
        channel=(110.0, 230.0),
        ceiling_offset=-12.0,
        road_crown_min=5.5,
        narrative_en=(
            "Tests severe dual vertical compression: a +1.5 m climate storm-surge rise raises "
            "HHWL to +4.5 m (pushing the required channel roof up to +26.5 m), while an "
            "adjacent coastal airport imposes a uniform upper airspace limit 12.0 m below the "
            "baseline. With shallow structural depth available, the optimizer must "
            "trade steel mass and heavier tube sections against tighter flexural stiffness."
        ),
        narrative_id=(
            "Menguji kondisi himpitan vertikal ganda: kenaikan muka air pasang ekstrem (+1,5 m "
            "sehingga HHWL menjadi +4,5 m dan batas bawah kanal +26,5 m) sekaligus pembatasan "
            "ruang udara bandara yang menetapkan batas ketinggian seragam 12,0 m di bawah "
            "batas acuan. Dengan tinggi struktural lebih dangkal, GA harus menyeimbangkan massa "
            "baja dan pemilihan pipa lebih besar agar lendutan tetap <= 400 mm."
        ),
        disclaimer_en=(
            "Academic stress-test scenario quantifying the structural mass, steel cost, and "
            "embodied carbon penalty imposed by simultaneous sea-level surge and airspace caps."
        ),
        disclaimer_id=(
            "Skenario uji tekan akademik untuk mengkuantifikasi penalti massa baja, biaya, "
            "dan jejak karbon akibat kombinasi kenaikan muka air laut dan batas ketinggian atas."
        ),
    ),
}


def get_case_study(key: str) -> SiteScenario:
    """Return a Case Study scenario by key, raising a helpful error if unknown."""
    if key not in CASE_STUDIES:
        valid = ", ".join(CASE_STUDIES)
        raise KeyError(f"Unknown case study '{key}'. Available keys: {valid}")
    return CASE_STUDIES[key]
