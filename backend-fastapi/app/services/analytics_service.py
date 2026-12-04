"""Analitik Mingguan, Saran AI (Kaplan-Meier + Random Forest), & Gamifikasi FocusLamp.

Saran jam belajar memakai algoritma yang SAMA dengan model utama (Random Forest), supaya proyek
hanya memakai satu algoritma ML.

Mengadopsi algoritma teruji dari `FocusLamp_GitHub/streamlit/focuslamp_core.py`
sehingga fitur rekomendasi AI mingguan & gamifikasi berjalan personal per-user.
"""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

WIB = timezone(timedelta(hours=7))
AMBANG_BERTAHAN = 0.60
PARUH_HARI = 7
DURASI_MAX = 60

REASON_LABEL = {
    "waktu_habis": "Waktu habis",
    "tombol_end": "Tombol END",
    "hp_diangkat": "HP diangkat",
    "ditinggal": "Ditinggal",
    "dashboard": "Stop dashboard",
}
REASON_TIP = {
    "hp_diangkat": "HP paling sering membuat sesi gagal. Letakkan HP di dock dan aktifkan mode Jangan Ganggu.",
    "ditinggal": "Kamu sering meninggalkan meja terlalu lama. Siapkan minum, buku, dan alat tulis sebelum mulai.",
    "tombol_end": "Kamu sering menghentikan sesi sendiri. Turunkan durasi dulu lalu naikkan bertahap.",
    "dashboard": "Beberapa sesi dihentikan dari dashboard. Hentikan hanya bila memang perlu.",
}


def _is_demo(s: pd.Series) -> pd.Series:
    return s.astype(str).str.lower().isin(["true", "1"])


def _bulat(m: float, step: int) -> int:
    return int(max(step, step * round(m / step)))


def _fmt_jam(j: float) -> str:
    return f"{int(j):02d}:{int(round((j % 1) * 60)) % 60:02d}"


def _prep(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["start"] = pd.to_datetime(d["start_ts"], unit="s", utc=True).dt.tz_convert("Asia/Jakarta")
    hari0 = d["start"].dt.normalize().min()
    d["minggu"] = ((d["start"].dt.normalize() - hari0).dt.days // 7 + 1).astype(int)
    d["target_min"] = d["target_s"] / 60.0
    d["fokus_min"] = d["focus_s"] / 60.0
    d["selesai"] = d["result"] == "SELESAI"
    d["gagal"] = (~d["selesai"]) & (d["end_reason"] != "dashboard")
    d["jam"] = d["start"].dt.hour + d["start"].dt.minute / 60.0
    d["cahaya"] = pd.to_numeric(d.get("avg_light_raw", 2000), errors="coerce").fillna(2000)
    umur_hari = (d["start"].max() - d["start"]).dt.total_seconds() / 86400.0
    d["bobot"] = 0.5 ** (umur_hari / PARUH_HARI)
    return d.sort_values("start").reset_index(drop=True)


HARI_PANJANG = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
JADWAL_JENDELA_HARI = 56      # riwayat 8 minggu terakhir
JADWAL_MIN_SESI_HARI = 2      # saran untuk satu hari baru muncul setelah ada 2 sesi di hari itu
JADWAL_MIN_SESI = 3


def _menit_aman(capai_menit: list[float]) -> int:
    """Durasi (kelipatan 5) yang berhasil dicapai di setidaknya 60% sesi. Rumus SAMA dengan aplikasi Android."""
    urut = sorted(capai_menit, reverse=True)
    k = max(1, math.ceil(0.6 * len(urut)))
    v = urut[k - 1]
    return int(min(120, max(5, math.floor(v / 5) * 5)))


def _jam_terbaik(jam: list[int], selesai: list[bool]) -> int:
    pilih = [j for j, ok in zip(jam, selesai) if ok] or list(jam)
    hitung: dict[int, int] = {}
    for j in pilih:
        hitung[j] = hitung.get(j, 0) + 1
    return sorted(hitung.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]


def jadwal_per_hari(df: pd.DataFrame, today: Any = None) -> dict[str, Any]:
    """Saran per hari dari riwayat SATU pengguna: hari apa, berapa menit, sekitar jam berapa.

    Bahasa hasilnya sehari-hari (untuk pengguna aplikasi). Rumusnya kembar dengan core/Advice.kt di Android.
    """
    if df is None or df.empty:
        return {"ok": False, "pesan": "Saran per hari muncul setelah kamu menyelesaikan beberapa sesi belajar."}
    d = df.copy()
    if "demo" in d.columns:
        d = d[~_is_demo(d["demo"])]
    start = pd.to_datetime(d["start_ts"], unit="s", utc=True).dt.tz_convert("Asia/Jakarta")
    today = today or datetime.now(WIB).date()
    batas = pd.Timestamp(today - timedelta(days=JADWAL_JENDELA_HARI)).date()
    d = d.assign(_tgl=start.dt.date, _hari=start.dt.dayofweek, _jam=start.dt.hour)
    d = d[d["_tgl"] >= batas]
    if len(d) < JADWAL_MIN_SESI:
        return {"ok": False, "pesan": f"Saran per hari muncul setelah minimal {JADWAL_MIN_SESI} sesi belajar (sekarang {len(d)})."}
    capai = (d["focus_s"].astype(float) / 60.0).tolist()
    selesai = (d["result"] == "SELESAI").tolist()
    umum_menit, umum_jam = _menit_aman(capai), _jam_terbaik(d["_jam"].astype(int).tolist(), selesai)

    hari: list[dict[str, Any]] = []
    for i, nama in enumerate(HARI_PANJANG):
        x = d[d["_hari"] == i]
        n = int(len(x))
        cukup = n >= JADWAL_MIN_SESI_HARI
        item: dict[str, Any] = {"hari": nama, "sesi": n, "cukup_data": cukup}
        if cukup:
            ok = (x["result"] == "SELESAI").tolist()
            item.update({
                "menit": _menit_aman((x["focus_s"].astype(float) / 60.0).tolist()),
                "jam": _jam_terbaik(x["_jam"].astype(int).tolist(), ok),
                "tuntas_pct": round(100.0 * sum(ok) / n),
            })
        hari.append(item)

    siap = [h for h in hari if h["cukup_data"]]
    teks = [f"{h['hari']}: belajar {h['menit']} menit, sekitar jam {h['jam']:02d}.00." for h in siap]
    if len(siap) < 7:
        teks.append(f"Hari lain: mulai dengan {umum_menit} menit sekitar jam {umum_jam:02d}.00 sampai datanya cukup.")
    terbaik = max(siap, key=lambda h: (h["tuntas_pct"], h["sesi"])) if siap else None
    return {
        "ok": True,
        "umum": {"menit": umum_menit, "jam": umum_jam},
        "hari": hari,
        "hari_terbaik": terbaik["hari"] if terbaik else None,
        "teks": teks,
    }


def kurva_bertahan(d: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, float]:
    t = np.where(d["gagal"], d["fokus_min"], d["target_min"]).astype(float)
    e = d["gagal"].to_numpy()
    w = d["bobot"].to_numpy()
    grid = np.round(np.arange(0, DURASI_MAX + 0.25, 0.25), 2)
    S = np.ones_like(grid)
    s = 1.0
    for ti in np.unique(t[e]):
        n_risk = w[t >= ti].sum()
        n_fail = w[(t == ti) & e].sum()
        if n_risk > 0:
            s *= 1.0 - n_fail / n_risk
        S[grid >= ti] = s
    return grid, S, float(t.max())


def peluang_di(grid: np.ndarray, S: np.ndarray, menit: float) -> float:
    return float(S[min(np.searchsorted(grid, menit, side="right") - 1, len(S) - 1)])


def model_jam(d: pd.DataFrame, durasi: int) -> dict[str, Any] | None:
    y = d["selesai"].astype(int)
    if len(d) < 12 or y.nunique() < 2 or d["start"].dt.hour.nunique() < 2:
        return None

    def fitur(jam, durasi_min, cahaya):
        jam = np.asarray(jam, dtype=float)
        return pd.DataFrame(
            {
                "jam_sin": np.sin(2 * np.pi * jam / 24),
                "jam_cos": np.cos(2 * np.pi * jam / 24),
                "durasi": np.broadcast_to(durasi_min, jam.shape).astype(float),
                "cahaya": np.broadcast_to(cahaya, jam.shape).astype(float),
            }
        )

    X = fitur(d["jam"], d["target_min"].to_numpy(), d["cahaya"].to_numpy())
    model = make_pipeline(StandardScaler(), RandomForestClassifier(
        n_estimators=100, max_depth=4, min_samples_leaf=2, class_weight="balanced", random_state=0))
    k = int(min(5, y.value_counts().min()))
    akurasi = (
        float(cross_val_score(model, X, y, cv=StratifiedKFold(k, shuffle=True, random_state=0)).mean())
        if k >= 2
        else float("nan")
    )
    model.fit(X, y, randomforestclassifier__sample_weight=d["bobot"].to_numpy())
    jam_kandidat = np.array(sorted(d["start"].dt.hour.unique()), dtype=float)
    peluang = model.predict_proba(fitur(jam_kandidat, durasi, d["cahaya"].median()))[:, 1]
    return {"jam": jam_kandidat.astype(int), "peluang": peluang, "akurasi": akurasi, "n": len(d)}


def compute_weekly_recommendation(df: pd.DataFrame, include_demo: bool = False) -> dict[str, Any]:
    """Hitung rekomendasi durasi timer mingguan (Perbandingan Mingguan + Kaplan-Meier + Random Forest)."""
    if df.empty:
        return {"ok": False, "pesan": "Belum ada riwayat sesi. Selesaikan minimal 3 sesi belajar terlebih dahulu."}
    if not include_demo:
        if "demo" in df.columns and _is_demo(df["demo"]).all():
            return {"ok": False, "pesan": "Semua sesi masih mode demo. Gunakan mode Normal atau aktifkan opsi ikutkan demo."}
        if "demo" in df.columns:
            df = df[~_is_demo(df["demo"])]
    if len(df) < 3:
        return {"ok": False, "pesan": f"Baru ada {len(df)} sesi normal; butuh minimal 3 sesi untuk rekomendasi AI."}

    d = _prep(df)
    mingguan = d.groupby("minggu").agg(
        sesi=("session_id", "count"),
        durasi_menit=("target_min", "median"),
        tingkat_selesai=("selesai", "mean"),
        ketercapaian=("completion_ratio", "mean"),
        fokus_menit=("fokus_min", "mean"),
        pergi_per_sesi=("away_count", "mean"),
        hp_diangkat=("dock_lift_count", "sum"),
        jam_mulai=("jam", "mean"),
    )
    step = 5 if d["target_min"].median() >= 10 else 1
    W = int(d["minggu"].max())
    akhir = d[d["minggu"] == W]
    if len(akhir) < 3:
        akhir = d.tail(7)
    T = _bulat(float(akhir["target_min"].mode().iloc[0]), step)
    di_T = akhir[(akhir["target_min"] - T).abs() < step / 2]
    rate = float(di_T["selesai"].mean())
    grid, S, horizon = kurva_bertahan(d)
    durasi_aman = max(
        [m for m in range(step, DURASI_MAX + 1, step) if m <= horizon + 1e-9 and peluang_di(grid, S, m) >= AMBANG_BERTAHAN]
        or [step]
    )

    poin: list[str] = []
    if rate >= 0.8:
        durasi = min(T + step, DURASI_MAX)
        poin.append(f"**{rate:.0%}** sesi {T} menit di minggu ke-{W} selesai penuh. Coba naikkan ke **{durasi} menit**.")
    elif rate >= 0.5:
        durasi = T
        poin.append(f"**{rate:.0%}** sesi {T} menit selesai di minggu ke-{W}. Pertahankan **{T} menit** sampai ≥ 80% tuntas.")
    else:
        berhenti = di_T.loc[di_T["gagal"], "fokus_min"].mean()
        durasi = max(step, min(durasi_aman, T - step))
        teks_b = f" Rata-rata berhenti di menit ke-**{berhenti:.0f}**." if pd.notna(berhenti) else ""
        poin.append(
            f"Hanya **{rate:.0%}** sesi {T} menit selesai di minggu ke-{W}.{teks_b} "
            f"Peluang bertahan sampai menit ke-{durasi} sebesar **{peluang_di(grid, S, durasi):.0%}**, "
            f"sehingga disarankan turun dulu ke **{durasi} menit**."
        )

    lalu = d[(d["minggu"] == W - 1) & ((d["target_min"] - T).abs() < step / 2)]
    if len(lalu) >= 3 and W > 1:
        rate_lalu = float(lalu["selesai"].mean())
        arah = "turun" if rate < rate_lalu - 0.1 else "naik" if rate > rate_lalu + 0.1 else "stabil"
        teks = f"Dibanding minggu ke-{W - 1}, tingkat selesai **{arah}** dari {rate_lalu:.0%} menjadi {rate:.0%}."
        if arah == "turun":
            sebab = []
            jl, jk = float(lalu["jam"].mean()), float(di_T["jam"].mean())
            if jk - jl >= 1:
                sebab.append(f"mulai belajar lebih malam ({_fmt_jam(jl)} ke {_fmt_jam(jk)})")
            hl, hk = float(lalu["dock_lift_count"].mean()), float(di_T["dock_lift_count"].mean())
            if hk - hl >= 0.3:
                sebab.append(f"HP lebih sering diangkat ({hl:.1f} ke {hk:.1f}x/sesi)")
            pl, pk = float(lalu["away_count"].mean()), float(di_T["away_count"].mean())
            if pk - pl >= 0.5:
                sebab.append(f"lebih sering pergi dari meja ({pl:.1f} ke {pk:.1f}x/sesi)")
            if sebab:
                teks += " Faktor terlihat: " + "; ".join(sebab) + "."
        poin.append(teks)

    mj = model_jam(d, durasi)
    if mj is not None:
        i = int(np.argmax(mj["peluang"]))
        poin.append(
            f"Jam belajar terbaik (Random Forest): sekitar **{mj['jam'][i]:02d}:00** "
            f"(peluang selesai {mj['peluang'][i]:.0%}, akurasi CV {mj['akurasi']:.0%} dari {mj['n']} sesi)."
        )

    gagal_akhir = akhir[akhir["gagal"]]
    if len(gagal_akhir) >= 2:
        utama = gagal_akhir["end_reason"].value_counts()
        if utama.index[0] in REASON_TIP:
            poin.append(
                f"Penyebab gagal utama: **{REASON_LABEL.get(utama.index[0], utama.index[0])}** "
                f"({int(utama.iloc[0])}/{len(gagal_akhir)} sesi). {REASON_TIP[utama.index[0]]}"
            )

    tabel = mingguan.copy()
    tabel["tingkat_selesai"] = (tabel["tingkat_selesai"] * 100).round(0).astype(int).astype(str) + "%"
    tabel["ketercapaian"] = (tabel["ketercapaian"] * 100).round(0).astype(int).astype(str) + "%"
    tabel["jam_mulai"] = tabel["jam_mulai"].map(_fmt_jam)
    tabel = tabel.round(1).rename_axis("Minggu ke-")

    return {
        "ok": True,
        "durasi": durasi,
        "durasi_sekarang": T,
        "minggu": W,
        "tingkat_selesai": rate,
        "durasi_aman": durasi_aman,
        "poin": poin,
        "tabel": tabel,
        "grid": grid,
        "S": S,
        "horizon": horizon,
        "mj": mj,
    }


def compute_gamification(sessions_df: pd.DataFrame, literacy_df: pd.DataFrame) -> dict[str, Any]:
    """Hitung Streak harian, Focus Score (0-100), dan Badge pencapaian user."""
    if sessions_df.empty:
        return {"current_streak": 0, "longest_streak": 0, "focus_score": 0, "total_pages": 0, "badges": []}

    completed = sessions_df[sessions_df["result"] == "SELESAI"].copy()
    dates = sorted(
        set(pd.to_datetime(completed["start_ts"], unit="s", utc=True).dt.tz_convert("Asia/Jakarta").dt.date)
    ) if not completed.empty else []

    longest = 0
    cur = 0
    prev = None
    for dt in dates:
        if prev is not None and (dt - prev).days == 1:
            cur += 1
        else:
            cur = 1
        longest = max(longest, cur)
        prev = dt

    today = datetime.now(WIB).date()
    current_streak = cur if (dates and (today - dates[-1]).days <= 1) else 0

    # Focus Score 0..100 (berdasarkan 7 hari terakhir / semua sesi bila < 7 hari)
    recent = sessions_df.tail(14)
    comp_rate = float((recent["result"] == "SELESAI").mean())
    avg_lifts = float(recent["dock_lift_count"].mean())
    avg_away = float(recent["away_count"].mean())
    score = int(np.clip(round(comp_rate * 75 + max(0.0, 15 - avg_lifts * 5) + max(0.0, 10 - avg_away * 3)), 0, 100))

    total_pages = int(literacy_df["pages_read"].sum()) if (not literacy_df.empty and "pages_read" in literacy_df) else 0

    badges: list[dict[str, str]] = []
    if len(completed) >= 1:
        badges.append({"code": "FIRST_FOCUS", "name": "First Focus", "desc": "Menuntaskan sesi belajar pertama"})
    if longest >= 7:
        badges.append({"code": "STREAK_7", "name": "7-Day Streak", "desc": "Konsisten fokus 7 hari berturut-turut"})
    if len(completed[completed["dock_lift_count"] == 0]) >= 5:
        badges.append({"code": "ZERO_DISTRACTION_5", "name": "Anti Angkat HP", "desc": "5+ sesi tuntas tanpa mengangkat HP"})
    if total_pages >= 100:
        badges.append({"code": "BOOKWORM_100", "name": "Bookworm 100", "desc": "Mencatat >= 100 halaman di Mode Literasi"})

    return {
        "current_streak": current_streak,
        "longest_streak": longest,
        "focus_score": score,
        "total_pages": total_pages,
        "badges": badges,
    }


def generate_preview_two_week_sessions(seed: int = 7) -> pd.DataFrame:
    """Data contoh 2 minggu (hanya untuk preview UI Saran AI saat riwayat nyata masih < 3 sesi)."""
    rng = random.Random(seed)
    hari0 = (datetime.now(WIB) - timedelta(days=14)).replace(hour=0, minute=0, second=0, microsecond=0)
    minggu2 = ["SELESAI", "hp_diangkat", "ditinggal", "hp_diangkat", "SELESAI", "tombol_end", "hp_diangkat"]
    rows = []
    for hari in range(14):
        target = 20 * 60
        if hari < 7:
            hasil, jam, alasan = "SELESAI", rng.choice([19, 19, 20]), "waktu_habis"
        else:
            alasan = minggu2[hari - 7]
            hasil = {"SELESAI": "SELESAI", "ditinggal": "DITINGGAL"}.get(alasan, "END_PAKSA")
            alasan = "waktu_habis" if alasan == "SELESAI" else alasan
            jam = rng.choice([19, 20]) if hasil == "SELESAI" else rng.choice([21, 21, 22])
        start = hari0 + timedelta(days=hari, hours=jam, minutes=rng.randint(0, 40))
        fokus = target if hasil == "SELESAI" else rng.randint(11 * 60, 16 * 60)
        pergi = rng.randint(0, 1) if hari < 7 else rng.randint(1, 3)
        away_s = pergi * rng.randint(20, 60)
        end = start + timedelta(seconds=fokus + away_s)
        rows.append(
            {
                "device": "fl-01",
                "session_id": f"preview-hist-{hari + 1:02d}",
                "start_ts": int(start.timestamp()),
                "end_ts": int(end.timestamp()),
                "target_s": target,
                "focus_s": fokus,
                "completion_ratio": round(fokus / target, 3),
                "result": hasil,
                "end_reason": alasan,
                "away_count": pergi,
                "away_total_s": away_s,
                "first_away_min": round(rng.uniform(9, 14), 1) if pergi else None,
                "dock_lift_count": int(alasan == "hp_diangkat") + (rng.randint(0, 1) if hari >= 7 else 0),
                "avg_light_raw": rng.randint(1500, 2600),
                "baseline_cm": 50.0,
                "demo": False,
            }
        )
    return pd.DataFrame(rows)
