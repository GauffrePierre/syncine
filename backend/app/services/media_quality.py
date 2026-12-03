"""Qualité des fichiers d'un titre de la bibliothèque Plex : définition, HDR, codecs, audio, langues.

Plex décrit chaque fichier (Media) et ses pistes (Stream : 1 vidéo, 2 audio, 3 sous-titres). Un film peut avoir
plusieurs versions (1080p et 4K) ; une série est résumée par groupes d'épisodes de même qualité.
"""

from collections import Counter

RESOLUTIONS = {"4k": "4K", "2160": "4K", "1080": "1080p", "720": "720p", "576": "SD", "480": "SD", "sd": "SD"}
VIDEO_CODECS = {"hevc": "HEVC", "h265": "HEVC", "h264": "H.264", "avc": "H.264", "av1": "AV1", "vp9": "VP9", "mpeg2video": "MPEG-2"}
AUDIO_CODECS = {"truehd": "TrueHD", "eac3": "Dolby Digital+", "ac3": "Dolby Digital", "dca": "DTS", "dts": "DTS", "aac": "AAC",
                "flac": "FLAC", "opus": "Opus", "mp3": "MP3", "pcm": "PCM", "vorbis": "Vorbis"}


def resolution(value) -> str | None:
    v = str(value or "").lower()
    return RESOLUTIONS.get(v) or (f"{v}p" if v.isdigit() else (v.upper() or None))


def _hdr(video: dict) -> str | None:
    if video.get("DOVIPresent") or "dovi" in str(video.get("displayTitle", "")).lower():
        return "Dolby Vision"
    trc = str(video.get("colorTrc") or "").lower()
    if trc == "smpte2084" or "hdr10" in str(video.get("displayTitle", "")).lower():
        return "HDR10"
    if trc == "arib-std-b67":
        return "HLG"
    return None


def _channels(stream: dict) -> str | None:
    layout = str(stream.get("audioChannelLayout") or "").split("(")[0]
    if layout and layout[0].isdigit():
        return layout
    n = stream.get("channels") or 0
    return {1: "1.0", 2: "2.0"}.get(n) or (f"{n - 1}.1" if n >= 3 else None)


def _audio(stream: dict) -> dict:
    codec = str(stream.get("codec") or "").lower()
    name = AUDIO_CODECS.get(codec, codec.upper() or None)
    profile = str(stream.get("profile") or "").lower()
    if codec in ("dca", "dts") and profile in ("ma", "dts-hd ma"):
        name = "DTS-HD MA"
    elif codec in ("dca", "dts") and "x" in profile:
        name = "DTS:X"
    text = " ".join(str(stream.get(k) or "") for k in ("displayTitle", "extendedDisplayTitle", "title")).lower()
    return {"codec": name, "channels": _channels(stream), "atmos": "atmos" in text,
            "language": stream.get("language") or stream.get("languageTag") or None,
            "_rank": 0 if stream.get("selected") else 1 if stream.get("default") else 2}


def version(media: dict) -> dict:
    """Une version d'un film (ou d'un épisode) : fichier, piste vidéo, pistes audio et sous-titres."""
    streams = [s for p in media.get("Part") or [] for s in p.get("Stream") or []]
    video = next((s for s in streams if s.get("streamType") == 1), {})
    audios = [_audio(s) for s in streams if s.get("streamType") == 2]
    if not audios and media.get("audioCodec"):  # liste d'épisodes : pas de pistes, seulement le résumé du fichier
        audios = [_audio({"codec": media.get("audioCodec"), "channels": media.get("audioChannels")})]
    size = sum(p.get("size") or 0 for p in media.get("Part") or [])
    return {
        "resolution": resolution(media.get("videoResolution")),
        "hdr": _hdr(video) if video else None,
        "video_codec": VIDEO_CODECS.get(str(media.get("videoCodec") or video.get("codec") or "").lower(), (media.get("videoCodec") or "").upper() or None),
        # Piste principale d'abord : celle choisie dans Plex, sinon la première marquée par défaut
        "audio": [{k: v for k, v in a.items() if k != "_rank"} for a in sorted(audios, key=lambda a: a["_rank"])],
        "subtitles": sorted({s.get("language") for s in streams if s.get("streamType") == 3 and s.get("language")}),
        "container": (media.get("container") or "").upper() or None,
        "size_gb": round(size / 1e9, 1) if size else None,
        "bitrate_mbps": round(media["bitrate"] / 1000, 1) if media.get("bitrate") else None,
    }


def movie(meta: dict) -> dict:
    """Film : ses versions, la meilleure d'abord (4K avant 1080p…)."""
    rank = {"4K": 0, "1080p": 1, "720p": 2, "SD": 3}
    versions = sorted((version(m) for m in meta.get("Media") or []), key=lambda v: rank.get(v["resolution"], 9))
    return {"versions": versions}


def _group_key(v: dict) -> tuple:
    a = v["audio"][0] if v["audio"] else {}
    return v["resolution"], v["video_codec"], a.get("codec"), a.get("channels")


def _groups(episodes: list[dict]) -> dict[tuple, dict]:
    groups: dict[tuple, dict] = {}
    for ep in episodes:
        for m in (ep.get("Media") or [])[:1]:
            v = version(m)
            g = groups.setdefault(_group_key(v), {**v, "episodes": 0, "seasons": Counter(), "sample": ep.get("ratingKey"), "size_gb": 0.0})
            g["episodes"] += 1
            g["seasons"][ep.get("parentIndex")] += 1
            g["size_gb"] = round(g["size_gb"] + (v["size_gb"] or 0), 1)
    return groups


def samples(episodes: list[dict], limit: int = 5) -> list[str]:
    """Un épisode par groupe de qualité (les plus fréquents), dont on lira la fiche complète."""
    groups = sorted(_groups(episodes).values(), key=lambda g: -g["episodes"])
    return [g["sample"] for g in groups[:limit] if g["sample"]]


def series(episodes: list[dict], details: dict[str, dict] | None = None) -> dict:
    """Série : groupes d'épisodes de même qualité (définition, codec, audio), le plus fréquent d'abord, avec leurs
    saisons. details : fiche complète d'un épisode par groupe (clé ratingKey), pour le HDR et les langues."""
    groups = _groups(episodes)
    out = []
    for g in sorted(groups.values(), key=lambda g: -g["episodes"]):
        full = (details or {}).get(g.pop("sample"))
        if full and full.get("Media"):
            detailed = version(full["Media"][0])
            g.update(hdr=detailed["hdr"], audio=detailed["audio"] or g["audio"], subtitles=detailed["subtitles"])
        g["seasons"] = sorted(s for s in g["seasons"] if s is not None)
        g["size_gb"] = g["size_gb"] or None
        g.pop("bitrate_mbps", None)  # débit d'un seul épisode : pas représentatif du groupe
        out.append(g)
    return {"episodes": sum(g["episodes"] for g in out), "versions": out}
